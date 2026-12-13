"""Send automation: effects that change with the song (Mike Senior: automate effects when sections need it).

Three layers, each switchable, all relative to the send level Mix Prep sets (lane value = send + offset):
  1. Section space - sparse sections (intros, breakdowns, quiet verses) a little wetter; the lead vocal a
                     little drier in the fullest sections so it stays clear when the band is busy.
  2. Delay throws  - the lead vocal's delay send jumps up on the last word before a vocal gap of at least a
                     bar, so the echoes fill the gap; at most one throw every 4 bars.
  3. Tail swells   - the vocal reverb swells on the last line before a long break (2 bars or more, e.g. the
                     end of a chorus); at most one every 8 bars.
"""
import numpy as np

from .automation import STRENGTH, _blocks, _mmss, lane_points

SPACE_ROLES = ("lead_vocal", "bgv", "choir", "acoustic", "piano", "electric", "lead_guitar", "steel", "fiddle",
               "mandolin", "dobro", "strings", "pad", "organ", "snare")


def plan_sends(tracks, recs, st, sections, bpm):
    mode = st.get("send_auto", "Off")
    s = STRENGTH.get(mode, 0.0)
    layers = dict(space=st.get("send_space", True), throws=st.get("send_throws", True),
                  swells=st.get("send_swells", True))
    if s <= 0 or not tracks:
        return dict(mode="Off", lanes={}, actions=[])
    n = min(t.band_db.shape[1] for t in tracks)
    dt = tracks[0].frame_dt
    bar = 4 * 60.0 / bpm if bpm else 2.0
    beat = bar / 4
    off = {}            # (track index, fx) -> offset array
    why = {}
    actions = []

    def add(i, fx, a, b, db_, reason):
        if abs(db_) < 0.5 or b <= a:
            return
        key = (i, fx)
        if key not in off:
            off[key] = np.zeros(n)
        off[key][a:b] += db_
        why.setdefault(key, {})
        why[key][reason] = why[key].get(reason, 0) + 1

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
        for x in sections:
            a, b = int(x["start"] / dt), min(int(x["end"] / dt), n)
            if x["end"] - x["start"] < 4:
                continue
            if x["level_db"] <= lo and hi - lo >= 3:
                for i, t in enumerate(tracks):
                    fx = send(i, "Reverb")
                    if fx and t.role in SPACE_ROLES:
                        add(i, fx, a, b, round(2.0 * s * 2) / 2, "wetter in the sparse sections")
                wet.append(f"{x['label']} at {_mmss(x['start'])}")
            elif x["level_db"] >= hi and hi - lo >= 3:
                for i in lead:
                    fx = send(i, "Reverb")
                    if fx:
                        add(i, fx, a, b, round(-1.5 * s * 2) / 2, "drier in the fullest sections, for clarity")
                dry.append(f"{x['label']} at {_mmss(x['start'])}")
        if wet:
            actions.append(f"Section space: reverb sends +{2.0 * s:.1f} dB in the sparse sections (" +
                           ", ".join(wet) + ")")
        if dry:
            actions.append(f"Section space: lead vocal reverb {-1.5 * s:.1f} dB in the fullest sections (" +
                           ", ".join(dry) + ")")

    # vocal gaps: (end of phrase frame, length of the gap in s)
    gaps = []
    if lead and lead_act.any():
        k, ends = 0, []
        while k < n:
            if lead_act[k]:
                j = k
                while j < n and lead_act[j]:
                    j += 1
                g = j
                while g < n and not lead_act[g]:
                    g += 1
                if j < n or g == n:
                    ends.append((j, (g - j) * dt))
                k = g
            else:
                k += 1
        gaps = [(e, L) for e, L in ends if L >= bar * 0.95 and e > 0]

    # 2) delay throws on the last word before a gap
    if layers["throws"] and gaps:
        thrown, last = 0, -1e9
        for i in lead:
            fx = send(i, "Delay")
            if not fx:
                continue
            for e, L in gaps:
                t_end = e * dt
                if t_end - last < 4 * bar:
                    continue
                a = max(int((t_end - 0.6) / dt), 0)
                b = min(int((t_end + beat) / dt), n)       # hold a beat into the gap, then back
                add(i, fx, a, b, round(min(8.0 * s, 10.0) * 2) / 2, "delay throw on the last word before a gap")
                thrown += 1
                last = t_end
            if thrown:
                actions.append(f"Delay throws: {tracks[i].name} delay send +{min(8.0 * s, 10.0):.0f} dB on the last "
                               f"word before {thrown} vocal gaps (at most one every 4 bars)")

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
                add(i, fx, a, b, round(3.0 * s * 2) / 2, "reverb swell into the break")
                if tracks[i].role == "lead_vocal":
                    swelled += 1
                    last = t_end
        if swelled:
            actions.append(f"Tail swells: vocal reverb +{3.0 * s:.1f} dB into {swelled} long breaks")

    lanes = {}
    for (i, fx), o in off.items():
        pts = lane_points(o, dt)
        if not pts:
            continue
        base = next(x["level_db"] for x in recs[i]["sends"] if x["fx"] == fx)
        lanes.setdefault(tracks[i].name, {})[fx] = dict(send_db=base, points=pts)
        recs[i]["notes"].append(f"{fx} send automation: " + "; ".join(f"{k} ({v}x)" for k, v in why[(i, fx)].items()))
    return dict(mode=mode, strength=s, layers=layers, lanes=lanes, actions=actions)
