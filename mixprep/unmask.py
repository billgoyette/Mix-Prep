"""Leftover masking: after the static EQ has made room (gently), a part can still cover the lead vocal or a
protected part in that part's key bands. A keyed dynamic band on the covering part removes the rest - it dips only
while the important part plays, and only where it's still covered.

Pro EQ's static bands ignore the sidechain; its dynamic bands follow it. One Pro EQ has one sidechain, so each
covering part gets dips keyed from one important part: the lead vocal first, then the most important protected
part.
"""
import numpy as np

from .analysis import BAND_CENTERS
from .vocalspace import mix_model

STEP = 3
COVERED = 0.35          # still covered in 35%+ of the important part's moments in a key band -> dip it
MAX_TOTAL = 4.0         # static cut + keyed dip, dB, never more than this at one spot (less is more)
# the sensitive bands of a victim: where a lead vocal's words are understood, or where an instrument's definition
# lives - not its body, where a little masking is part of a blend
VOCAL_BAND = (BAND_CENTERS >= 1000) & (BAND_CENTERS <= 4000)
INSTR_BAND = (BAND_CENTERS >= 500) & (BAND_CENTERS <= 5000)
MAX_OFFENDERS = 2       # per victim: only the worst
MIN_GAIN = 5            # percentage points the dip must uncover, or it isn't worth a keyed band


def _fmt(f):
    return f"{f / 1000:g} kHz" if f >= 1000 else f"{f:.0f} Hz"


def leftover_masking(tracks, recs, st, dip_range=(1.0, 2.0), max_total=MAX_TOTAL):
    from .strategy import protected, prio
    from .balancecheck import _overlap
    parts, n, dt = mix_model(tracks, recs)
    idx = sorted(parts)
    sl = slice(0, n, STEP)
    P = {i: parts[i][0][:, sl] for i in idx}
    act = {i: tracks[i].frame_active[:n][sl] for i in idx}
    pan = {i: recs[i].get("pan", 0) for i in idx}
    important = [i for i in idx if tracks[i].role == "lead_vocal" or protected(tracks[i])]
    important.sort(key=lambda i: (tracks[i].role != "lead_vocal", -prio(tracks[i])))
    keyed_by = {}                      # covering part -> the one key it listens to
    moves = []
    for w in important:
        tw = tracks[w]
        aw = act[w]
        if aw.sum() < 20:
            continue
        Pw = P[w][:, aw]
        m = Pw.mean(axis=1)
        band = VOCAL_BAND if tw.role == "lead_vocal" else INSTR_BAND
        keyb = band & (m >= m[band].max() * 10 ** (-12 / 10))
        live = 10 * np.log10(np.maximum(Pw, 1e-30)) > (10 * np.log10(np.maximum(np.percentile(Pw, 95, axis=1,
                                                                                            keepdims=True), 1e-30)) - 30)
        cands = []
        for l in idx:
            if l == w or l in important:
                continue
            tl = tracks[l]
            rl = recs[l]
            if tl.role == tw.role or tl.role in ("kick", "bass"):
                continue                                # same kind of part, or the low end (handled by the kick duck)
            other_keys = {d["key"] for d in rl["dynamic_eq"] if d["key"] not in ("self", tw.name)}
            if other_keys or keyed_by.get(l, tw.name) != tw.name:
                continue                                # its Pro EQ already listens to another part
            if (aw & act[l]).sum() < 20:
                continue
            ov = _overlap(tw, pan[w], tl, pan[l])
            Pl = P[l][:, aw] * ov
            cov = np.zeros(len(BAND_CENTERS))
            for b in np.where(keyb)[0]:
                cells = live[b]
                if cells.sum() >= 10:
                    cov[b] = float((Pl[b, cells] >= Pw[b, cells]).mean())
            b = int(np.argmax(cov))
            if cov[b] < COVERED:
                continue
            # how bad: how often it covers the victim there, weighted by how much louder it is when it does
            cells = live[b]
            ex = 10 * np.log10(np.maximum(Pl[b, cells], 1e-30) / np.maximum(Pw[b, cells], 1e-30))
            cands.append((cov[b] * (1 + max(0.0, float(np.median(ex[ex > 0]))) / 6 if (ex > 0).any() else 1), l, b,
                          cov[b], Pl))
        cands.sort(key=lambda c: -c[0])
        for _, l, b, c0, Pl in cands[:MAX_OFFENDERS]:
            tl, rl = tracks[l], recs[l]
            f = float(BAND_CENTERS[b])
            if any(d.get("key") == tw.name and abs(np.log2(d["freq"] / f)) < 0.5 for d in rl["dynamic_eq"]):
                continue                                # already dips there for this part
            static = sum(-c["gain"] for c in rl.get("eq_candidates", [])
                         if c["gain"] < 0 and not c.get("shelf") and abs(np.log2(c["freq"] / f)) < 0.5)
            lo_, hi_ = dip_range
            rng = min(hi_, max(lo_, lo_ + (c0 - COVERED) * 4 * (hi_ - lo_)))   # small by default: 1-2 dB
            rng = min(rng, max_total - static)
            if rng < 1.0:
                continue
            rng = round(rng, 1)
            g = 10 ** (-rng / 10 * np.exp(-0.5 * (np.log2(BAND_CENTERS / f) * 1.4 * 1.5) ** 2))
            after = float(((Pl[b, live[b]] * g[b]) >= Pw[b, live[b]]).mean())
            if (c0 - after) * 100 < MIN_GAIN:
                continue                                # a dip this size wouldn't uncover enough to be worth it
            rl["dynamic_eq"].append(dict(freq=f, range_db=-rng, q=1.4, key=tw.name, leftover=True,
                                         why=f"Leftover masking: still covers {tw.name} at {_fmt(f)} in "
                                             f"{c0 * 100:.0f}% of its moments after the EQ - dips only while "
                                             f"{tw.name} plays"))
            keyed_by[l] = tw.name
            moves.append(dict(part=tl.name, key=tw.name, freq=f, range_db=-rng, static_db=-round(static, 1),
                              before=round(c0 * 100), after=round(after * 100)))
    return dict(moves=moves)


def text_lines(lo):
    if not lo:
        return []
    L = ["", "LEFTOVER MASKING (keyed EQ after the static EQ): "
             + (f"{len(lo['moves'])} keyed dip(s)" if lo.get("moves") else "nothing left to fix")]
    for m in lo.get("moves", []):
        L.append(f"  {m['part']}: {m['range_db']:+.1f} dB @ {_fmt(m['freq'])} while {m['key']} plays"
                 + (f" (on top of a {m['static_db']:+.1f} dB static cut)" if m["static_db"] else "")
                 + f" - covered {m['before']}% -> {m['after']}% of {m['key']}'s moments there")
    return L


def html(lo, esc):
    if not lo:
        return ""
    if not lo.get("moves"):
        return ("<h2>Leftover masking</h2><p class=meta>After the static EQ, nothing still covers the lead vocal or a "
                "protected part in its key bands - no keyed dips needed.</p>")
    rows = "".join(
        f"<tr><td>{esc(m['part'])}</td><td>{esc(m['key'])}</td><td>{_fmt(m['freq'])}</td>"
        f"<td>{m['range_db']:+.1f} dB</td><td>{(str(m['static_db']) + ' dB') if m['static_db'] else '-'}</td>"
        f"<td>{m['before']}% → {m['after']}%</td></tr>" for m in lo["moves"])
    return ("<h2>Leftover masking</h2><p class=meta>After the static EQ has made room, these parts still covered "
            "the lead vocal or a protected part in its key bands. Each gets a dynamic Pro EQ band keyed from that "
            "part: it dips only while the important part plays - how deep follows the Masking dips setting (Medium: 1-2 dB, "
            "never more than 4 dB with the static cut).</p>"
            "<table><tr><th>Part</th><th>Keyed from</th><th>At</th><th>Dip</th><th>Static cut there</th>"
            f"<th>Covered (before → with the dip)</th></tr>{rows}</table>")
