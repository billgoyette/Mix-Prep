"""Balance check: does every part sit where it should? Report only, unless gentle fixes are chosen.

All measured on Mix Prep's model of the mix (vocalspace.mix_model), only where each part plays:

  - Balance window (Mike Senior's fader trick, measured): how far a part can come down before the rest of the
    mix masks it ("disappears"), and how far up before it starts masking a more important part ("sticks out").
    A part sitting close to either edge is flagged.
  - Loudness follows importance: each part's loudness *inside* the mix (partial loudness: what's left of it
    after the masking by everything else, Moore-Glasberg style, exponent 0.2) against its priority. A clearly
    less important part that's louder than a more important one is an inversion.
  - Earns its place: how much the mix's loudness changes when the part is muted. A part that changes almost
    nothing is buried or doubles something else.
  - Featured parts: how steady a featured instrument is against the band in its own spots (where the lead
    vocal isn't singing).
"""
import numpy as np

from .analysis import BAND_CENTERS
from .vocalspace import AW, _db, mix_model

ALPHA = 0.2              # loudness exponent (Zwicker/Moore ~0.2-0.23)
DETECT = 0.1             # a part is heard in a band when it's within 10 dB of everything else there (complex
                         # sounds are still followed well below the level of the rest - onsets, pitch, timing)
GONE = 0.05              # "disappears": heard in fewer than 5% of its own moments
STEP = 3                 # use every 3rd frame - plenty for averages, fast
FEATURED = ("lead_guitar", "fiddle", "steel", "dobro", "harmonica", "mandolin", "banjo", "piano", "organ")
BED = ("pad", "strings", "choir", "room", "overheads", "organ")


_GROUPED = {}
MULTI_MIC = ("kick", "snare", "bass")


def _instrument(t):
    """Group key: kick and snare mics by role, bass DI/amp by role; everything else is its own part."""
    return t.role if t.role in MULTI_MIC else ("own", t.name)


def _centroid(P):
    w = P.mean(axis=1)
    return float(np.exp((np.log(BAND_CENTERS) * w).sum() / max(w.sum(), 1e-30)))


def _live(P):
    """Cells where a part has something to say: within 30 dB of its own strong level in that band."""
    L = _db(P)
    return L > (np.percentile(L, 95, axis=1, keepdims=True) - 30)


def _share(P, R, live, g=1.0):
    if not live.any():
        return 0.0
    return float(((P * g) >= DETECT * R)[live].mean())


def _partial(P, R, floor):
    Pw, Rw = P * AW[:, None], R * AW[:, None]
    return float((((Pw + Rw + floor) ** ALPHA) - ((Rw + floor) ** ALPHA)).sum(axis=0).mean())


def check(tracks, recs, st, automation=None, model=None, prio=None):
    from .strategy import prio as _prio, depth
    prio = prio or _prio
    _GROUPED.clear()
    parts, n, dt = model or mix_model(tracks, recs, automation)
    if len(parts) < 3:
        return None
    # one instrument recorded with several mics (Kick In/Out, Snare Top/Bottom, bass DI/amp, a guitar's two mics)
    # is judged as one part: the lead mic carries it
    groups = {}
    for i in sorted(parts):
        key = _instrument(tracks[i])
        groups.setdefault(key, []).append(i)
    merged = {}
    for key, members in groups.items():
        if len(members) == 1:
            merged[members[0]] = parts[members[0]]
            continue
        lead_m = max(members, key=lambda j: float(parts[j][0].sum()))
        merged[lead_m] = (sum(parts[j][0] for j in members), parts[lead_m][1])
        names = [tracks[j].name for j in members]
        _GROUPED[tracks[lead_m].name] = names
    parts = merged
    idx = sorted(parts)
    sl = slice(0, n, STEP)
    P = {i: parts[i][0][:, sl] for i in idx}
    act = {i: tracks[i].frame_active[:n][sl] for i in idx}
    T = sum(P.values())
    floor = float(np.percentile((T * AW[:, None]).sum(axis=0), 5)) * 1e-3 + 1e-12
    pr = {i: prio(tracks[i]) for i in idx}
    out = []
    pl = {}
    for i in idx:
        a = act[i]
        if a.sum() < 20:
            continue
        Pi, R = P[i][:, a], (T - P[i])[:, a]
        pl[i] = _partial(Pi, R, floor)
    lead = [i for i in idx if tracks[i].role == "lead_vocal"]
    vocal_on = np.zeros_like(next(iter(act.values())))
    for i in lead:
        vocal_on |= act[i]
    total_l = _partial(T, np.zeros_like(T), floor)

    for i in idx:
        if i not in pl:
            continue
        t = tracks[i]
        a = act[i]
        Pi, R = P[i][:, a], (T - P[i])[:, a]
        live = _live(Pi)
        base = _share(Pi, R, live)
        # down: the cut (dB) at which it's heard in under 15% of its own moments
        down = None
        for cut in range(0, 25):
            if _share(Pi, R, live, 10 ** (-cut / 10)) < GONE:
                down = cut
                break
        # up: the lift at which a more important part playing at the same time loses 15% of its heard moments
        up = None
        higher = sorted([j for j in pl if pr[j] > pr[i] + 5 and j != i], key=lambda j: -pr[j])[:3]
        for lift in range(0, 16):
            g = 10 ** (lift / 10)
            hit = False
            for j in higher:
                both = act[i] & act[j]
                if both.sum() < 20:
                    continue
                Pj, Rj = P[j][:, both], (T - P[j])[:, both]
                lj = _live(Pj)
                b0 = _share(Pj, Rj, lj)
                b1 = _share(Pj, Rj + (g - 1) * P[i][:, both], lj)
                if b0 > 0 and (b0 - b1) / b0 >= 0.15:
                    hit = True
                    break
            if hit:
                up = lift
                break
        # earns its place: mix loudness with and without it
        without = _partial(T - P[i], np.zeros_like(T), floor)
        contrib = (total_l - without) / max(total_l, 1e-12) * 100
        nm = t.name if t.name not in _GROUPED else f"{t.role.capitalize()} ({' + '.join(_GROUPED[t.name])})"
        r = dict(name=nm, role=t.role, centroid=_centroid(P[i][:, a]), prio=round(pr[i]), heard=round(base * 100), down=down, up=up,
                 loudness=round(pl[i], 3), contrib=round(contrib, 1), flags=[], fix=0.0)
        bed = t.role in BED or depth(t) < 0
        if bed:
            pass                                   # pads, strings beds, room mics: felt more than heard
        elif down is not None and down <= 1 and t.role != "lead_vocal":
            r["flags"].append(("check", f"Buried: heard in only {base * 100:.0f}% of its "
                               f"moments - it disappears with a {down} dB pull"))
            r["fix"] = 1.0
        elif down is not None and down <= 3 and not bed and t.role != "lead_vocal":
            r["flags"].append(("note", f"Close to disappearing: gone with a {down} dB pull"))
            r["fix"] = 0.5
        if up is not None and up == 0:
            r["flags"].append(("check", "Sticks out: already masking a more important part"))
            r["fix"] = -1.0
        elif up is not None and up <= 2:
            r["flags"].append(("note", f"Close to masking a more important part: {up} dB more and it would"))
        if contrib < 1.0 and not bed and t.role not in ("kick", "snare") and r["fix"] >= 0 and down is not None \
                and down <= 6:
            r["flags"].append(("note", f"Barely changes the mix when muted ({contrib:.1f}% of its loudness) - "
                               "buried, or doubling another part"))
        # featured: steadiness in its own spots
        if t.role in FEATURED or depth(t) > 0:
            spot = a & ~vocal_on
            seg = max(int(round(1.0 / (dt * STEP))), 1)
            k = spot.sum() // seg
            if k >= 6:
                ps = (P[i][:, spot] * AW[:, None]).sum(axis=0)
                rs = ((T - P[i])[:, spot] * AW[:, None]).sum(axis=0)
                d = _db(ps[:k * seg].reshape(k, seg).mean(axis=1)) - _db(rs[:k * seg].reshape(k, seg).mean(axis=1))
                d = d[d > d.max() - 20]
                spread = float(np.std(d)) if len(d) >= 4 else 0.0
                r["spots"] = round(spread, 1)
                if spread > 4.0:
                    r["flags"].append(("note", f"Uneven in its own spots: {spread:.1f} dB spread against the band - "
                                       "ride the quiet parts of its fills or solo"))
        out.append(r)

    # loudness follows importance: a clearly less important part louder than a more important one
    inv = []
    for r in out:
        for q in out:
            if q is r or q["prio"] < r["prio"] + 15:
                continue
            if r["role"] in BED or q["role"] in BED:
                continue
            if abs(np.log2(r["centroid"] / q["centroid"])) > 1.0:
                continue                           # different ranges: loudness isn't a contest there
            if r["loudness"] > q["loudness"] * 1.25:
                inv.append((r, q))
    inv.sort(key=lambda rq: -(rq[0]["loudness"] / max(rq[1]["loudness"], 1e-9)))
    seen = set()
    inversions = []
    for r, q in inv:
        if r["name"] in seen:
            continue
        seen.add(r["name"])
        ratio = r["loudness"] / max(q["loudness"], 1e-9)
        inversions.append(dict(louder=r["name"], than=q["name"],
                               text=f"{r['name']} sounds louder in the mix than {q['name']} "
                                    f"({ratio:.1f}x its loudness), though {q['name']} matters more"))
        if r["fix"] >= 0:
            r["fix"] = -min(1.5, 10 * np.log10(ratio) * 2)
        if len(inversions) >= 4:
            break

    n_check = sum(1 for r in out for f in r["flags"] if f[0] == "check") + 0
    n_note = sum(1 for r in out for f in r["flags"] if f[0] == "note") + len(inversions)
    status = "check" if n_check else "note" if n_note else "ok"
    summary = {"ok": "Every part has its place - nothing buried, nothing in the way",
               "note": f"{n_note} thing{'s' if n_note != 1 else ''} to look at",
               "check": f"{n_check} part{'s' if n_check != 1 else ''} out of place"
                        + (f", {n_note} more to look at" if n_note else "")}[status]
    return dict(status=status, summary=summary, parts=out, inversions=inversions)


def fixes(bc, max_db=1.5):
    """Gentle fader nudges from the check: {track name: dB}."""
    if not bc:
        return {}
    return {r["name"]: round(max(-max_db, min(max_db, r["fix"])), 1) for r in bc["parts"] if abs(r["fix"]) >= 0.5}


def text_lines(bc):
    if not bc:
        return []
    L = ["", f"BALANCE CHECK: {bc['summary']}",
         "  part: heard in % of its moments | disappears with a pull of | masks a more important part with a lift of"
         " | share of the mix's loudness"]
    for r in sorted(bc["parts"], key=lambda r: -r["prio"]):
        dn = f"{r['down']} dB" if r["down"] is not None else "24+ dB"
        up = f"{r['up']} dB" if r["up"] is not None else "-" if r["role"] == "lead_vocal" else "15+ dB"
        L.append(f"  {r['name']}: {r['heard']}% | {dn} | {up} | {r['contrib']:.0f}%"
                 + (f" | own spots {r['spots']} dB" if "spots" in r else ""))
        for s, txt in r["flags"]:
            L.append(f"      [{s}] {txt}")
    for v in bc["inversions"]:
        L.append(f"  [note] Inversion: {v['text']}")
    if bc.get("applied"):
        L.append("  Gentle fixes applied: " + ", ".join(f"{k} {v:+.1f} dB" for k, v in bc["applied"].items()))
    return L


def html(bc, esc):
    if not bc:
        return ""
    col = {"ok": "#2e7d32", "note": "#b26a00", "check": "#c62828"}
    rows = ""
    for r in sorted(bc["parts"], key=lambda r: -r["prio"]):
        dn = f"{r['down']} dB" if r["down"] is not None else "24+ dB"
        up = f"{r['up']} dB" if r["up"] is not None else "-" if r["role"] == "lead_vocal" else "15+ dB"
        fl = "<br>".join(f"<span style='color:{col[s]}'><b>{s}</b></span> {esc(t)}" for s, t in r["flags"])
        rows += (f"<tr><td>{esc(r['name'])}</td><td>{r['heard']}%</td><td>{dn}</td><td>{up}</td>"
                 f"<td>{r['contrib']:.0f}%</td><td>{fl}</td></tr>")
    inv = "".join(f"<li>{esc(v['text'])}</li>" for v in bc["inversions"])
    ap = ""
    if bc.get("applied"):
        ap = "<p><b>Gentle fixes applied:</b> " + esc(", ".join(f"{k} {v:+.1f} dB" for k, v in bc["applied"].items())) + "</p>"
    return (f"<h2>Balance check</h2><p><b>{esc(bc['summary'])}</b></p>"
            "<p class=meta>Mike Senior's fader trick, measured on Mix Prep's model of this mix: how far each part "
            "can come down before the rest masks it, and how far up before it starts masking a more important "
            "part. Close to either edge is a tight spot; a big pull to disappear means it's well clear. "
            "Also: whether loudness inside the mix follows importance, and how much each part adds.</p>"
            f"{ap}<table><tr><th>Part</th><th>Heard</th><th>Disappears with a pull of</th>"
            f"<th>Masks a more important part with a lift of</th><th>Share of the mix</th><th>Flags</th></tr>"
            f"{rows}</table>" + (f"<p><b>Loudness vs importance</b></p><ul>{inv}</ul>" if inv else ""))
