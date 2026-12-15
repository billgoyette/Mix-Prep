"""Volume automation: rides, fills and section shape, written as volume-lane envelopes.

Three layers, each switchable, all gentle (a few dB at most), changing per phrase, not per word:
  1. Rides     - the lead vocal is held steady against the band around it (soft lines up, loud lines down);
                 backing vocals likewise; any other part that suddenly jumps out is pulled back.
  2. Fills     - between vocal phrases, fill instruments (lead/electric guitar, piano, steel, fiddle...)
                 come up a little; pads, strings, organ and choir tuck down a little under the lead.
  3. Sections  - the fullest sections (likely choruses) get a small lift; crowded sections are listed with
                 the parts that add least, as ideas to thin out for effect (suggestions, not written).
The offsets are relative to each track's fader: the lane value = fader + offset.
Works on the per-frame levels already measured (~40 ms frames).
"""
import numpy as np

STRENGTH = {"Off": 0.0, "Gentle": 0.6, "Normal": 1.0, "Strong": 1.4}
FILL_ROLES = ("lead_guitar", "electric", "piano", "steel", "dobro", "fiddle", "harmonica", "mandolin", "banjo")
UNDER_ROLES = ("pad", "strings", "organ", "choir")
NO_RIDE = ("kick", "snare", "toms", "hats", "overheads", "room", "drums", "bass")
RAMP = 0.25            # seconds for each change


def _db(x):
    return 10 * np.log10(np.maximum(x, 1e-30))


def _mmss(sec):
    return f"{int(sec // 60)}:{int(sec % 60):02d}"


def _blocks(active, dt, max_len):
    """Phrases: runs of activity (gaps under 0.3 s bridged), split into pieces no longer than max_len."""
    n = len(active)
    act = active.copy()
    gap = int(0.3 / dt)
    i = 0
    while i < n:                       # bridge short gaps
        if not act[i]:
            j = i
            while j < n and not act[j]:
                j += 1
            if 0 < i and j < n and j - i <= gap:
                act[i:j] = True
            i = j
        else:
            i += 1
    out, i = [], 0
    step = max(int(max_len / dt), 1)
    while i < n:
        if act[i]:
            j = i
            while j < n and act[j]:
                j += 1
            for a in range(i, j, step):
                b = min(a + step, j)
                if (b - a) * dt >= 0.5:
                    out.append((a, b))
            i = j
        else:
            i += 1
    return out


def lane_points(off, dt):
    """Offsets per frame -> breakpoints (seconds, dB): hold each value, ramp RAMP seconds at each change."""
    n = len(off)
    o = np.round(off * 2) / 2
    # no change may last less than half a second: absorb short runs into the run before them
    minrun = max(int(0.5 / dt), 1)
    k = 0
    while k < n:
        j = k
        while j < n and o[j] == o[k]:
            j += 1
        if j - k < minrun and k > 0:
            o[k:j] = o[k - 1]
        k = j
    if not np.any(np.abs(o) >= 0.5):
        return None
    pts = [(0.0, float(o[0]))]
    for k in range(1, n):
        if o[k] != o[k - 1]:
            tk = k * dt
            pts.append((max(tk - RAMP / 2, pts[-1][0] + 0.01), float(o[k - 1])))
            pts.append((tk + RAMP / 2, float(o[k])))
    pts.append((n * dt, float(o[-1])))
    return [(round(a, 3), round(b, 1)) for a, b in pts]


def plan_automation(tracks, recs, st, sections, depth, bpm):
    mode = st.get("automation", "Off")
    s = STRENGTH.get(mode, 0.0)
    layers = dict(rides=st.get("auto_rides", True), fills=st.get("auto_fills", True),
                  sections=st.get("auto_sections", True))
    if s <= 0 or not tracks:
        return dict(mode="Off", lanes={}, actions=[], thin=[])
    n = min(t.band_db.shape[1] for t in tracks)
    dt = tracks[0].frame_dt
    bar = 4 * 60.0 / bpm if bpm else 2.0
    phrase = max(2 * bar, 3.0)              # ride resolution: about two bars
    gain = [10 ** (r["fader_db"] / 10) for r in recs]
    lev = [(10 ** (t.band_db[:, :n] / 10)).sum(axis=0) * g for t, g in zip(tracks, gain)]   # power per frame
    act = [t.frame_active[:n] for t in tracks]
    off = [np.zeros(n) for _ in tracks]          # dB offset per frame per track
    why = [dict() for _ in tracks]
    actions = []
    lead = [i for i, t in enumerate(tracks) if t.role == "lead_vocal"]
    lead_act = np.zeros(n, bool)
    for i in lead:
        lead_act |= act[i]

    def add(i, a, b, db_, reason):
        if abs(db_) < 0.4:
            return
        off[i][a:b] += db_
        why[i][reason] = why[i].get(reason, 0) + 1

    # 1) rides
    if layers["rides"]:
        acc_idx = [i for i, t in enumerate(tracks) if t.role not in ("lead_vocal", "bgv", "choir")]
        acc = sum(lev[i] for i in acc_idx) if acc_idx else np.full(n, 1e-12)
        for i, t in enumerate(tracks):
            if t.role in NO_RIDE:
                continue
            blocks = _blocks(act[i], dt, phrase)
            if len(blocks) < 3:
                continue
            if t.role in ("lead_vocal", "bgv", "choir"):
                # steady against the band around it
                rel = np.array([_db(lev[i][a:b][act[i][a:b]].mean()) - _db(acc[a:b].mean()) for a, b in blocks])
                ref = float(np.median(rel))
                cap_up, cap_dn = (3.0, 3.0) if t.role == "lead_vocal" else (2.0, 3.0)
                for (a, b), r_ in zip(blocks, rel):
                    d = float(np.clip((ref - r_) * 0.6 * s, -cap_dn, cap_up))
                    if abs(d) >= 1.0:
                        add(i, a, b, round(d * 2) / 2, "lifted soft lines / eased loud lines against the band"
                            if t.role == "lead_vocal" else "kept the stack steady against the band")
            else:
                # any other part: only pull back the bits that jump out
                lv = np.array([_db(lev[i][a:b][act[i][a:b]].mean()) for a, b in blocks])
                med = float(np.median(lv))
                for (a, b), l_ in zip(blocks, lv):
                    if l_ > med + 4 and not recs[i].get("protected"):     # Protected: never turned down
                        d = float(np.clip(-(l_ - med - 3) * 0.6 * s, -3.0, 0))
                        add(i, a, b, round(d * 2) / 2, "pulled back where it jumps out")
        if lead:
            actions.append("Rides: lead vocal held steady against the band phrase by phrase (up to +/-3 dB); "
                           "backing vocals kept steady; parts that jump out pulled back")

    # 2) fills between vocal phrases
    if layers["fills"] and lead and lead_act.any():
        # vocal phrases as blocks, gaps between them (at least half a bar) are fill spots
        gaps, i0 = [], None
        for k in range(n):
            if not lead_act[k] and i0 is None:
                i0 = k
            elif lead_act[k] and i0 is not None:
                if (k - i0) * dt >= max(0.5 * bar, 1.0) and i0 > 0:
                    gaps.append((i0, k))
                i0 = None
        sung = lead_act
        for i, t in enumerate(tracks):
            d_ = depth(t)
            if t.role in FILL_ROLES and d_ > -0.5:
                hits = 0
                for a, b in gaps:
                    if act[i][a:b].mean() > 0.5:
                        add(i, a, b, round(1.5 * s * 2) / 2, "up a little between vocal phrases (fill)")
                        hits += 1
                if hits:
                    actions.append(f"Fills: {t.name} up {1.5 * s:.1f} dB in {hits} gaps between vocal phrases")
            elif t.role in UNDER_ROLES and not recs[i].get("protected"):
                for a, b in _blocks(sung & act[i], dt, phrase):
                    add(i, a, b, round(-1.0 * s * 2) / 2, "tucked under the lead while it sings")

    # 2b) Protected parts other than the lead vocal (a solo, a key acoustic, a hook line): while one plays, the
    # unprotected parts that crowd its own range make a little room, phrase by phrase - the same courtesy the lead
    # vocal gets. Only parts that really share its range move, and never the lead, the foundation or another
    # protected part.
    if layers["fills"]:
        keep = [i for i, t in enumerate(tracks) if recs[i].get("protected") and t.role != "lead_vocal"]
        bed = ("lead_vocal", "kick", "snare", "bass", "drums", "toms", "hats", "overheads", "room")
        for p_ in keep:
            tp = tracks[p_]
            on_p = act[p_]
            if on_p.sum() * dt < 4:
                continue
            spec = (10 ** (tp.band_db[:, :n][:, on_p] / 10)).mean(axis=1)
            k = int(np.argmax(spec))
            band = slice(max(k - 3, 0), k + 4)          # about an octave either side of where it is strongest
            mine = (10 ** (tp.band_db[band, :n] / 10)).sum(axis=0)
            moved = []
            for i, t in enumerate(tracks):
                if i == p_ or recs[i].get("protected") or t.role in bed:
                    continue
                both = on_p & act[i]
                if both.sum() * dt < 2:
                    continue
                theirs = (10 ** (t.band_db[band, :n] / 10)).sum(axis=0) * 10 ** ((recs[i]["fader_db"] -
                                                                                   recs[p_]["fader_db"]) / 10)
                share = float(np.median(theirs[both] / (mine[both] + 1e-30)))
                if share < 0.3:                          # sits well under it already
                    continue
                for a, b in _blocks(both, dt, phrase):
                    add(i, a, b, round(-1.5 * s * 2) / 2, f"made room for {tp.name} (protected) while it plays")
                moved.append(t.name)
            if moved:
                actions.append(f"Protected {tp.name} kept clear: {', '.join(moved)} ease back while it plays")

    # 3) section shape
    thin = []
    if layers["sections"] and sections:
        lvls = np.array([x["level_db"] for x in sections])
        hi = float(np.percentile(lvls, 75)) if len(lvls) > 2 else float(lvls.max())
        lifted = []
        from .analysis import fullest
        named = any(x.get("arranger") for x in sections) and any(x.get("kind") == "chorus" for x in sections)
        full = fullest(sections) if named else [x["level_db"] >= hi for x in sections]
        for x, is_full in zip(sections, full):
            a, b = int(x["start"] / dt), min(int(x["end"] / dt), n)
            if is_full and (x["end"] - x["start"]) >= 6:
                for i in range(len(tracks)):
                    if not recs[i].get("layer"):       # energy layers already add the lift by coming in
                        add(i, a, b, round(1.0 * s * 2) / 2, "fullest section lifted a touch")
                lifted.append(f"{x['label']} at {_mmss(x['start'])}")
            # crowded: many parts playing - list the ones that add least (back, sharing bands with others)
            playing = [i for i, t in enumerate(tracks) if t.name in x["playing"]]
            if len(playing) >= 12:
                cand = sorted((i for i in playing if tracks[i].role not in
                               ("lead_vocal", "kick", "snare", "bass", "drums") and not recs[i].get("protected")),
                              key=lambda i: (depth(tracks[i]), float(_db(lev[i][a:b].mean()))))
                if cand:
                    thin.append(dict(section=x["label"], at=_mmss(x["start"]), parts=len(playing),
                                     candidates=[tracks[i].name for i in cand[:4]]))
        if lifted:
            actions.append("Sections: +" + f"{1.0 * s:.1f}" + " dB on the fullest sections (" + ", ".join(lifted) + ")")

    # breakpoints: hold each value, ramp RAMP seconds at each change
    lanes = {}
    for i, t in enumerate(tracks):
        pts = lane_points(off[i], dt)
        if not pts:
            continue
        lanes[t.name] = dict(fader_db=recs[i]["fader_db"], points=pts)
        recs[i]["notes"].append("Volume automation: " + "; ".join(f"{k} ({v}x)" for k, v in why[i].items()))
    return dict(mode=mode, strength=s, layers=layers, lanes=lanes, actions=actions, thin=thin)
