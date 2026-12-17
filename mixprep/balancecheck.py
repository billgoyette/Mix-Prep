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


# ---------------------------------------------------------------- Mono first: balance in mono, pan out, trim
# Studio Pro channels use a -3 dB (constant power) pan law; stereo channels pan as a balance control.
SPEAKER_FLOOR = 0.25     # two speakers reach both ears: even hard-panned parts still mask each other a little


def _lr(t, pan):
    """Amplitude share of a part in the left and right speaker (squares sum to 1)."""
    p = max(-100.0, min(100.0, float(pan))) / 100.0
    if getattr(t, "is_stereo", False):
        l, r = (1.0 if p <= 0 else 1.0 - p), (1.0 if p >= 0 else 1.0 + p)
        s = l + r
        return np.sqrt(l / s), np.sqrt(r / s)
    th = (p + 1) * np.pi / 4
    return float(np.cos(th)), float(np.sin(th))


def _balance_gain(t, pan):
    """A stereo channel's panner is a balance control (0 dB at centre): panning turns the opposite side down, so
    the track loses level. Power relative to centred; 1.0 for mono channels (-3 dB constant power keeps level)."""
    if not getattr(t, "is_stereo", False):
        return 1.0
    p = max(-100.0, min(100.0, float(pan))) / 100.0
    l, r = (1.0 if p <= 0 else 1.0 - p), (1.0 if p >= 0 else 1.0 + p)
    return (l * l + r * r) / 2


def _corr(t):
    return float(np.clip(t.m.get("correlation", 1.0), 0.0, 1.0)) if getattr(t, "is_stereo", False) else 1.0


def _overlap(ti, pi, tj, pj):
    li, ri = _lr(ti, pi)
    lj, rj = _lr(tj, pj)
    raw = (li * lj + ri * rj) ** 2
    raw *= 0.6 + 0.4 * min(_corr(ti), _corr(tj))       # a wide, decorrelated pair crowds the centre less
    return SPEAKER_FLOOR + (1 - SPEAKER_FLOOR) * raw


def _mono_factor(t, pan):
    """Level in the mono fold-down relative to the part centred (1.0); hard-panned mono parts give 0.5 (-3 dB)."""
    l, r = _lr(t, pan)
    return (1 + 2 * _corr(t) * l * r) / 2 * (2 / (1 + _corr(t)))


def pan_out(tracks, recs, automation=None, max_db=1.5):
    """Mono first: the levels were set with every part in the middle (the worst case for masking). Panning a part
    away from the others unmasks it; trim it by just enough (<= max_db) that it's no more audible than in that mono
    balance - but never so far that it fades in the mono fold-down. Returns the report and {name: trim dB}."""
    from .strategy import protected
    parts, n, dt = mix_model(tracks, recs, automation)
    idx = sorted(parts)
    sl = slice(0, n, STEP)
    pan = {i: recs[i].get("pan", 0) for i in idx}
    P = {i: parts[i][0][:, sl] for i in idx}             # mix_model already applies the stereo balance loss
    T = sum(P.values())
    rows, trims = [], {}
    for i in idx:
        t = tracks[i]
        a = t.frame_active[:n][sl]
        if a.sum() < 20:
            continue
        Pi = P[i][:, a]
        live = _live(Pi)
        Rc = (T - P[i])[:, a]                                                    # everything in the middle
        Rs = sum(P[j][:, a] * _overlap(t, pan[i], tracks[j], pan[j]) for j in idx if j != i)
        mi = _mono_factor(t, pan[i])
        Rm = sum(P[j][:, a] * _mono_factor(tracks[j], pan[j]) for j in idx if j != i)
        h_c = _share(Pi, Rc, live)
        h_s = _share(Pi, Rs, live)
        h_m = _share(Pi * mi, Rm, live)
        trim = 0.0
        if abs(pan[i]) >= 15 and t.role != "lead_vocal" and not protected(t) and h_s > h_c + 0.03:
            for k in range(1, int(max_db / 0.25) + 1):
                g = 10 ** (-0.25 * k / 10)
                if _share(Pi * g, Rs, live) <= h_c + 0.01:
                    trim = -0.25 * k
                    break
            else:
                trim = -max_db
            # keep it alive in mono: don't trim below 60% of its centred audibility in the fold-down
            while trim < 0 and _share(Pi * mi * 10 ** (trim / 10), Rm, live) < 0.6 * h_c:
                trim += 0.25
            trim = round(trim, 2)
            if trim < 0:
                trims[t.name] = trim
        h_s2 = _share(Pi * 10 ** (trim / 10), Rs, live)
        if abs(pan[i]) < 15:
            continue                                   # centred parts: nothing changes when the others pan out
        rows.append(dict(name=t.name, pan=round(float(pan[i])), centred=round(h_c * 100), stereo=round(h_s2 * 100),
                         stereo_before=round(h_s * 100), mono=round(_share(Pi * mi * 10 ** (trim / 10), Rm, live) * 100),
                         trim=trim, mono_gone=_share(Pi * mi * 10 ** (trim / 10), Rm, live) < GONE <= h_c))
    return dict(rows=rows, trims=trims), trims


def mono_first_text(mf):
    if not mf:
        return []
    L = ["", "MONO FIRST: balanced with every part in the middle, then panned out (-3 dB pan law); "
             "centred parts are unchanged",
         "  part (pan): heard all centred | heard in stereo, before -> after the trim | heard in the mono fold-down"
         " | trim"]
    for r in mf["rows"]:
        L.append(f"  {r['name']} ({r['pan']:+d}): {r['centred']}% | {r['stereo_before']}% -> {r['stereo']}% | "
                 f"{r['mono']}% | {r['trim']:+.2f} dB" + ("  [check] disappears in mono" if r["mono_gone"] else ""))
    return L


def mono_first_html(mf, esc):
    if not mf:
        return ""
    rows = "".join(
        f"<tr><td>{esc(r['name'])}</td><td>{r['pan']:+d}</td><td>{r['centred']}%</td>"
        f"<td>{r['stereo_before']}% → {r['stereo']}%</td><td>{r['mono']}%"
        + (" <b style='color:#c62828'>disappears</b>" if r["mono_gone"] else "") +
        f"</td><td>{r['trim']:+.2f} dB</td></tr>" for r in mf["rows"])
    return ("<h2>Mono first</h2><p class=meta>The balance was set with every part in the middle - the worst case "
            "for masking, like mixing on one speaker. Then the parts were panned out. A part panned away from the "
            "others is easier to hear, so it was trimmed by just enough (at most 1.5 dB) to be no more audible than "
            "in the mono balance - but never so far that it fades when the mix is folded to mono.</p>"
            "<table><tr><th>Part</th><th>Pan</th><th>Heard, all centred</th><th>Heard in stereo (before → after "
            f"trim)</th><th>Heard in mono fold-down</th><th>Trim</th></tr>{rows}</table>")


# ---------------------------------------------------------------- car & room: what disappears under noise
# Headphones hide nothing; a car's road noise (strong in the lows, falling ~5 dB/octave above 100 Hz) and a room's
# background (about pink) mask the quieter supporting parts first. Played at a normal level the music sits about
# 12 dB above the road noise in a car and 20 dB above the background in a room (A-weighted).
LISTEN = {"Car": ("road noise", 12.0), "Room": ("pink background", 20.0)}


def _noise(kind, T):
    f = BAND_CENTERS
    shape = np.where(f <= 100, 0.0, -5 * np.log2(f / 100)) if kind == "Car" else np.zeros_like(f)
    N = 10 ** (shape / 10)
    mix_a = float((T * AW[:, None]).sum(axis=0).mean())
    return N * mix_a / float((N * AW).sum()) * 10 ** (-LISTEN[kind][1] / 10)


def translation(tracks, recs, automation=None, max_db=1.5, bed_max_db=2.0, bc=None):
    """Each part's share of heard moments in quiet, in a room and in a car. Flags supporting parts the car takes
    away, and beds too low to be heard even in quiet; the fixes raise them, gently, never into masking a more
    important part (the Balance check's lift margin)."""
    from .strategy import protected, depth
    parts, n, dt = mix_model(tracks, recs, automation)
    idx = sorted(parts)
    sl = slice(0, n, STEP)
    P = {i: parts[i][0][:, sl] for i in idx}
    T = sum(P.values())
    noise = {k: _noise(k, T) for k in LISTEN}
    margin = {}
    for r in (bc or {}).get("parts", []):
        margin[r["name"]] = r.get("up")
    rows, fixes = [], {}
    for i in idx:
        t = tracks[i]
        a = t.frame_active[:n][sl]
        if a.sum() < 20 or t.role == "lead_vocal":
            continue
        Pi, R = P[i][:, a], (T - P[i])[:, a]
        live = _live(Pi)
        q = _share(Pi, R, live)
        room = _share(Pi, R + noise["Room"][:, None], live)
        car = _share(Pi, R + noise["Car"][:, None], live)
        bed = t.role in BED or depth(t) < 0
        flag, need = None, 0.0
        if q >= 0.08 and car < 0.65 * q:
            flag = f"Fades in the car: heard {q * 100:.0f}% of its moments in quiet, {car * 100:.0f}% with road noise"
            target = 0.75 * q
            cap = bed_max_db if bed else max_db
        elif q < (0.05 if bed else 0.08) and t.role not in ("room", "overheads"):
            flag = (f"Too low to be heard even in quiet ({q * 100:.0f}% of its moments) - it vanishes in a car; "
                    "try Supporting parts: Present")
            target = 0.06 if bed else 0.10
            cap = bed_max_db if bed else max_db
        if flag:
            g_db = 0.0
            for k in range(1, int(cap / 0.25) + 1):
                g = 10 ** (0.25 * k / 10)
                ok = _share(Pi * g, R + noise["Car"][:, None], live) >= target if "Fades" in flag else \
                    _share(Pi * g, R, live) >= target
                g_db = 0.25 * k
                if ok:
                    break
            up = margin.get(t.name)
            if up is not None:
                g_db = min(g_db, max(0.0, up - 0.5))     # never into masking a more important part
            if protected(t):
                g_db = 0.0 if False else g_db
            need = round(g_db, 2)
            if need >= 0.25:
                fixes[t.name] = need
        rows.append(dict(name=t.name, quiet=round(q * 100), room=round(room * 100), car=round(car * 100),
                         flag=flag, fix=need))
    worst = [r for r in rows if r["flag"]]
    summary = ("Supporting parts hold up in a room and a car" if not worst else
               f"{len(worst)} part{'s' if len(worst) != 1 else ''} fade{'s' if len(worst) == 1 else ''} in a car or "
               f"are too low to hear")
    return dict(rows=rows, summary=summary, status="note" if worst else "ok"), fixes


def translation_text(tr):
    if not tr:
        return []
    L = ["", f"CAR & ROOM TEST: {tr['summary']}",
         "  part: heard in quiet | room (background 20 dB under the music) | car (road noise 12 dB under)"]
    for r in tr["rows"]:
        L.append(f"  {r['name']}: {r['quiet']}% | {r['room']}% | {r['car']}%"
                 + (f"  [note] {r['flag']}" if r["flag"] else ""))
    if tr.get("applied"):
        L.append("  Gentle fixes applied: " + ", ".join(f"{k} {v:+.2f} dB" for k, v in tr["applied"].items()))
    return L


def translation_html(tr, esc):
    if not tr:
        return ""
    rows = "".join(f"<tr><td>{esc(r['name'])}</td><td>{r['quiet']}%</td><td>{r['room']}%</td><td>{r['car']}%</td>"
                   f"<td>{esc(r['flag'] or '')}</td></tr>" for r in tr["rows"])
    ap = ""
    if tr.get("applied"):
        ap = "<p><b>Gentle fixes applied:</b> " + esc(", ".join(f"{k} {v:+.2f} dB" for k, v in tr["applied"].items())) + "</p>"
    return (f"<h2>Car &amp; room test</h2><p><b>{esc(tr['summary'])}</b></p>"
            "<p class=meta>Headphones hide nothing. Played in a room (background noise about 20 dB under the music) "
            "or a car (road noise about 12 dB under, strongest in the lows), the quieter supporting parts disappear "
            "first. Each part's share of heard moments in quiet, in a room and in a car, on Mix Prep's model of this "
            f"mix. The lead vocal is covered by the Vocal space check.</p>{ap}"
            "<table><tr><th>Part</th><th>Quiet</th><th>Room</th><th>Car</th><th></th></tr>"
            f"{rows}</table>")
