"""Send automation: effects that change with the song (Mike Senior: automate effects when sections need it).

Three layers, each switchable, all relative to the send level Mix Prep sets (lane value = send + offset):
  1. Section space - vocals a little wetter in sparse sections (intros, breakdowns, quiet verses); the lead vocal a
                     little drier in the fullest sections so it stays clear when the band is busy.
  2. Delay throws  - the lead vocal's delay send jumps up on the last word before a vocal gap of at least a
                     bar, so the echoes fill the gap; at most one throw every 4 bars.
  3. Tail swells   - the vocal reverb swells on the last line before a long break (2 bars or more, e.g. the
                     end of a chorus); at most one every 8 bars.
"""
import numpy as np

from .automation import RAMP, STRENGTH, _blocks, _mmss, lane_points

THROW_WHERE = ["After every phrase", "At most every 2 bars", "At most every 4 bars", "Section ends only"]
THROW_LEAD_ROLES = ("lead_guitar", "steel", "fiddle", "harmonica", "dobro")
SPACE_ROLES = ("lead_vocal", "bgv", "choir")      # subtle, and on the vocals: the band keeps its space


def plan_sends(tracks, recs, st, sections, bpm):
    mode = st.get("send_auto", "Off")
    s = STRENGTH.get(mode, 0.0)
    layers = dict(space=st.get("send_space", True), throws=st.get("send_throws", True),
                  swells=st.get("send_swells", True))
    from .color import COLOR_WHEN, COLOR_FX
    color_when = st.get("color_when", COLOR_WHEN[0])
    color_on = (color_when != COLOR_WHEN[0] and bool(sections)
                and any(x.get("color") for r in recs for x in r.get("sends", [])))
    if (s <= 0 and not color_on) or not tracks:
        return dict(mode="Off", lanes={}, actions=[])
    if s <= 0:          # send automation off: only the color buses move with the song
        layers = dict(space=False, throws=False, swells=False)
    n = min(t.band_db.shape[1] for t in tracks)
    dt = tracks[0].frame_dt
    bar = 4 * 60.0 / bpm if bpm else 2.0
    beat = bar / 4
    off = {}            # (track index, fx) -> offset array, throws included (fallback: throws ride the delay send)
    off_nt = {}         # the same without the throws (used when the song has a Throw channel)
    thr = {}            # track index -> (delay fx, 0/1 array of throw windows)
    why = {}
    actions = []

    def add(i, fx, a, b, db_, reason, throw=False):
        if abs(db_) < 0.5 or b <= a:
            return
        key = (i, fx)
        if key not in off:
            off[key] = np.zeros(n)
        off[key][a:b] += db_
        if throw:
            if i not in thr:
                thr[i] = (fx, np.zeros(n))
            thr[i][1][a:b] = 1.0
        else:
            if key not in off_nt:
                off_nt[key] = np.zeros(n)
            off_nt[key][a:b] += db_
        why.setdefault(key, {})
        why[key][reason] = why[key].get(reason, 0) + 1

    def last_word_onset(t, e, dt):
        """Seconds where the last word / note before frame e starts: after the last dip in the phrase's level
        (a syllable gap or consonant), looking back up to 2.5 s. Falls back to 1 s before the phrase end."""
        fl = 10 * np.log10(np.sum(10 ** (t.band_db[:, :e] / 10), axis=0) + 1e-20) if e > 0 else np.zeros(0)
        k0 = max(e - int(2.5 / dt), 0)
        w = fl[k0:e]
        if w.size < 4:
            return max(e * dt - 1.0, 0.0)
        ref = float(np.percentile(w, 75))
        loud = np.where(w >= ref - 6.0)[0]
        if not loud.size:
            return max(e * dt - 1.0, k0 * dt)
        w = w[:int(loud[-1]) + 1]                    # drop the decaying tail after the last word
        # a dip = a low point the voice comes back up from (a word fading out at the end isn't one)
        look = max(int(0.2 / dt), 2)
        dips = [k for k in range(w.size - 1) if w[k] < ref - 5.0 and w[k + 1:k + 1 + look].max() >= w[k] + 4.0]
        if not dips:
            return max(e * dt - 1.0, k0 * dt)
        k = dips[-1] + 1                             # the word starts right after the last dip
        return (k0 + k) * dt

    def send(i, kind):
        return next((x["fx"] for x in recs[i].get("sends", []) if x["fx"].startswith(kind)), None)

    lead = [i for i, t in enumerate(tracks) if t.role == "lead_vocal"]
    lead_act = np.zeros(n, bool)
    for i in lead:
        lead_act |= tracks[i].frame_active[:n]

    # 1) section space
    if layers["space"] and sections and len(sections) >= 3:
        lv = np.array([x["level_db"] for x in sections])
        lo, hi = float(np.percentile(lv, 25)), float(np.percentile(lv, 75))
        wet, dry = [], []
        from .analysis import fullest, sparse
        full_, thin_ = fullest(sections), sparse(sections)
        for x, is_full, is_thin in zip(sections, full_, thin_):
            a, b = int(x["start"] / dt), min(int(x["end"] / dt), n)
            if x["end"] - x["start"] < 4:
                continue
            if is_thin:
                for i, t in enumerate(tracks):
                    fx = send(i, "Reverb")
                    if fx and t.role in SPACE_ROLES:
                        add(i, fx, a, b, round(1.5 * s * 2) / 2, "wetter in the sparse sections")
                wet.append(f"{x['label']} at {_mmss(x['start'])}")
            elif is_full:
                for i in lead:
                    fx = send(i, "Reverb")
                    if fx:
                        add(i, fx, a, b, round(-1.0 * s * 2) / 2, "drier in the fullest sections, for clarity")
                dry.append(f"{x['label']} at {_mmss(x['start'])}")
        if wet:
            actions.append(f"Section space: vocal reverb +{1.5 * s:.1f} dB in the sparse sections (" +
                           ", ".join(wet) + ")")
        if dry:
            actions.append(f"Section space: lead vocal reverb {-1.0 * s:.1f} dB in the fullest sections (" +
                           ", ".join(dry) + ")")

    def phrase_gaps(act):
        """(end-of-phrase frame, gap length in s) for gaps of about a bar or more."""
        k, ends = 0, []
        while k < n:
            if act[k]:
                j = k
                while j < n and act[j]:
                    j += 1
                g = j
                while g < n and not act[g]:
                    g += 1
                if j < n or g == n:
                    ends.append((j, (g - j) * dt))
                k = g
            else:
                k += 1
        return [(e, L) for e, L in ends if L >= bar * 0.95 and e > 0]

    gaps = phrase_gaps(lead_act) if lead and lead_act.any() else []

    # 2) delay throws (trailing echoes) on the last word / note before a gap
    where = st.get("throw_where", THROW_WHERE[2])
    spacing = {THROW_WHERE[0]: 0.0, THROW_WHERE[1]: 2 * bar, THROW_WHERE[2]: 4 * bar}.get(where, 0.0)
    ends_only = where.startswith("Section")
    amount = float(st.get("throw_db", 6)) * (s / 1.0 if s < 1 else 1.0) * (1.15 if s > 1 else 1.0)
    amount = round(max(1.0, min(amount, 14.0)) * 2) / 2
    throwers = list(lead)
    if st.get("throw_leads", False):
        throwers += [i for i, t in enumerate(tracks) if t.role in THROW_LEAD_ROLES]
    if layers["throws"]:
        for i in throwers:
            fx = send(i, "Delay")
            if not fx:
                continue
            g_i = gaps if i in lead else phrase_gaps(tracks[i].frame_active[:n])
            thrown, last = 0, -1e9
            for e, L in g_i:
                t_end = e * dt
                if ends_only and L < 2 * bar:
                    continue
                if t_end - last < spacing:
                    continue
                # all the way up just before the last word starts, so the echo carries the whole word
                on = last_word_onset(tracks[i], e, dt)
                a = max(int((on - RAMP / 2 - 0.08) / dt), 0)
                b = min(int((t_end + beat) / dt), n)       # hold a beat into the gap, then back to the baseline
                add(i, fx, a, b, amount, "trailing echo on the last note before a gap", throw=True)
                thrown += 1
                last = t_end
            if thrown:
                actions.append(f"Delay throws: {tracks[i].name} {fx} send +{amount:.1f} dB over its baseline on the "
                               f"last {'word' if i in lead else 'note'} before {thrown} gaps ({where.lower()})")

    # 3) tail swells before long breaks
    if layers["swells"] and gaps:
        swelled, last = 0, -1e9
        for i in lead + [i for i, t in enumerate(tracks) if t.role in ("bgv", "choir")]:
            fx = send(i, "Reverb")
            if not fx:
                continue
            for e, L in gaps:
                t_end = e * dt
                if L < 2 * bar or t_end - last < 8 * bar:
                    continue
                a = max(int((t_end - 1.0) / dt), 0)
                b = min(int((t_end + min(L, 2 * bar)) / dt), n)
                add(i, fx, a, b, round(2.0 * s * 2) / 2, "reverb swell into the break")
                if tracks[i].role == "lead_vocal":
                    swelled += 1
                    last = t_end
        if swelled:
            actions.append(f"Tail swells: vocal reverb +{2.0 * s:.1f} dB into {swelled} long breaks")

    # 4) color buses (Exciter, Bass Grit, Double) follow the arrangement
    if color_on:
        from .analysis import fullest
        from .color import ALWAYS_DOUBLED, BACK_DB, target_name
        named = any(x.get("arranger") for x in sections)
        full_ = fullest(sections)
        top = max(x["level_db"] for x in sections)
        offs = []
        for x, f in zip(sections, full_):
            if color_when == COLOR_WHEN[1]:
                big = (x.get("kind") in ("chorus", "bridge")) if named else f
                offs.append(0.0 if big else BACK_DB)
            else:       # follow the energy: about 1.5 dB less per dB the section is under the fullest one
                offs.append(round(max(BACK_DB, min(0.0, 1.5 * (x["level_db"] - top))) * 2) / 2)
        moved = set()
        for i, t in enumerate(tracks):
            for snd in recs[i].get("sends", []):
                fx = snd["fx"]
                if fx not in COLOR_FX:
                    continue
                if fx == "Double" and t.role == "lead_vocal" and target_name(st) in ALWAYS_DOUBLED:
                    continue
                for x, o in zip(sections, offs):
                    a, b = int(x["start"] / dt), min(int(x["end"] / dt), n)
                    add(i, fx, a, b, o, "color back in the smaller sections" if color_when == COLOR_WHEN[1]
                        else "color follows the energy")
                moved.add(fx)
        if moved:
            if color_when == COLOR_WHEN[1]:
                big = [f"{x['label']}" for x, o in zip(sections, offs) if o == 0]
                actions.append(f"Color ({', '.join(sorted(moved))}): full in " + ", ".join(big) +
                               f"; {BACK_DB:.0f} dB in the other sections")
            else:
                actions.append(f"Color ({', '.join(sorted(moved))}) follows the energy: " +
                               ", ".join(f"{x['label']} {o:+.1f}" for x, o in zip(sections, offs)) + " dB")

    def lanes_of(offs):
        out = {}
        for (i, fx), o in offs.items():
            pts = lane_points(o, dt)
            if pts:
                base = next(x["level_db"] for x in recs[i]["sends"] if x["fx"] == fx)
                out.setdefault(tracks[i].name, {})[fx] = dict(send_db=base, points=pts)
        return out

    throws = {}
    for i, (fx, w) in thr.items():
        pts = lane_points(w, dt)
        if pts:
            base = next(x["level_db"] for x in recs[i]["sends"] if x["fx"] == fx)
            throws[tracks[i].name] = dict(delay_fx=fx, on_db=round(base + amount, 1), points=pts)
            if not any(x["fx"] == "Throw" for x in recs[i]["sends"]):
                recs[i]["sends"].append(dict(fx="Throw", level_db=-80.0, throw=True))
    lanes = {}
    for (i, fx), o in off.items():
        pts = lane_points(o, dt)
        if not pts:
            continue
        base = next(x["level_db"] for x in recs[i]["sends"] if x["fx"] == fx)
        lanes.setdefault(tracks[i].name, {})[fx] = dict(send_db=base, points=pts)
        recs[i]["notes"].append(f"{fx} send automation: " + "; ".join(f"{k} ({v}x)" for k, v in why[(i, fx)].items()))
    return dict(mode=mode if s > 0 else "Color only", strength=s, layers=layers, lanes=lanes, lanes_base=lanes_of(off_nt), throws=throws,
                actions=actions)
