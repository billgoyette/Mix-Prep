"""Phrase leveling: even out phrase-to-phrase level inside a track, the way riding the fader would - only where
the intent is clear.

For each chosen track, in place (like Normalize; the untouched original is kept in Mix Prep/Originals):
  1. Phrases: vocal lines split at breaths of 0.25 s or more; for instruments, stretches split at 0.6 s rests and
     at least 1.5 s long (a strum or a note isn't a phrase - the groove's accents stay). Long stretches with no gap
     are cut into ~4 s pieces at their quietest moment. Each gets a level from its louder half.
  2. Intent: a phrase is compared with the phrases in the 7 s before it and the 7 s after it. Only where those
     two sides agree (within 2.5 dB) - a steady passage - is a phrase that sticks out treated as unintended.
     Where they disagree (a verse rising into a chorus, a build, a drop) nothing is touched: that's the
     performance. A phrase more than 7 dB off its neighbours is left too - a shout or a whisper is meant.
  3. Leveling: the phrase moves part of the way back toward its neighbours (Gentle half, capped at 3 dB; Medium
     three quarters, capped at 4.5 dB). Corrections under 0.5 dB are skipped, so running it again changes
     next to nothing. Gain changes ramp in the gaps between phrases (or over 40 ms where there's no gap), never
     mid-note, and no boost pushes a peak past -1 dBFS.
"""
import os
import shutil

import numpy as np

from .normalize import BACKUP_DIR, CEILING, _chunks, _decode, _encode, _format

STRENGTHS = ["Off", "Gentle", "Medium"]
TRACKS = ["Vocals", "Vocals and bass", "All but drums and percussion"]
AMOUNT = {"Gentle": (0.5, 3.0), "Medium": (0.75, 4.5)}
HOP = 0.05            # s, analysis frame
GAP = 0.25            # s, a gap this long ends a phrase
MIN_PHRASE = 0.3      # s, shorter bits (a breath, a click) are not leveled on their own
MAX_PIECE = 8.0       # s, longer stretches are cut into ~4 s pieces
SIDE = 7.0            # s, neighbours looked at on each side
AGREE = 2.5           # dB, the two sides must agree this well for the intent to count as clear
OUTLIER = 7.0         # dB, further off than this is deliberate
MIN_MOVE = 0.5        # dB

_DRUMS = ("kick", "snare", "toms", "hihat", "overheads", "room", "cymbals", "drums", "percussion", "shaker",
          "tambourine", "claps", "perc_loop", "drum_loop")


def wanted(role, tracks):
    base = role or "other"
    if tracks == "Vocals":
        return "vocal" in base or base in ("bgv", "choir")
    if tracks == "Vocals and bass":
        return "vocal" in base or base in ("bgv", "choir") or "bass" in base
    return base not in _DRUMS


def _phrases(lv, act, vocal=True):
    """[(start frame, end frame)] of the phrases. Vocals: lines split at 0.25 s breaths. Instruments: a strum or
    a note is not a phrase - stretches split at 0.6 s rests, at least 1.5 s long, so the groove's accents stay."""
    gap = int(round((GAP if vocal else 0.6) / HOP))
    min_len = MIN_PHRASE if vocal else 1.5
    runs, i, n = [], 0, len(act)
    while i < n:
        if not act[i]:
            i += 1
            continue
        j = i
        while j < n and act[j]:
            j += 1
        runs.append([i, j])
        i = j
    merged = []
    for r in runs:
        if merged and r[0] - merged[-1][1] < gap:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    out = []
    piece = int(4.0 / HOP)
    for s, e in merged:
        if (e - s) * HOP <= MAX_PIECE:
            out.append((s, e))
            continue
        cur = s
        while e - cur > int(MAX_PIECE / HOP):
            lo, hi = cur + piece // 2, min(e, cur + piece + piece // 2)
            cut = lo + int(np.argmin(lv[lo:hi]))
            out.append((cur, cut))
            cur = cut
        out.append((cur, e))
    return [(s, e) for s, e in out if (e - s) * HOP >= min_len]


def plan(x, sr, strength, vocal=True):
    """Every phrase of one track with its correction (0 = left alone). Returns (phrases, stats)."""
    k, cap = AMOUNT[strength]
    mono = x.mean(axis=1) if x.ndim > 1 else x
    hop = max(1, int(sr * HOP))
    n = len(mono) // hop
    if n < 40:
        return [], dict(phrases=0)
    ms = (mono[:n * hop] ** 2).reshape(n, hop).mean(axis=1)
    lv = 10 * np.log10(ms + 1e-20)
    floor = np.percentile(lv, 10)
    act = lv > max(lv.max() - 35.0, floor + 10.0, -70.0)
    ph = _phrases(lv, act, vocal)
    if len(ph) < 3:
        return [], dict(phrases=len(ph))
    lev, mid, dur = [], [], []
    for s, e in ph:
        seg = lv[s:e]
        top = seg[seg >= np.median(seg)]                  # its louder half: notes, not tails
        lev.append(10 * np.log10(np.mean(10 ** (top / 10)) + 1e-20))
        mid.append((s + e) / 2 * HOP)
        dur.append((e - s) * HOP)
    lev, mid, dur = np.array(lev), np.array(mid), np.array(dur)

    def side_level(sel):
        if sel.sum() < 2 or dur[sel].sum() < 1.5:
            return None
        o = np.argsort(lev[sel])
        c = np.cumsum(dur[sel][o])
        return float(lev[sel][o][np.searchsorted(c, c[-1] / 2)])     # duration-weighted median

    moves, held_change, held_big = [], 0, 0
    allp = [dict(start=s_ * HOP, end=e_ * HOP, gain_db=0.0) for s_, e_ in ph]
    for i, (s, e) in enumerate(ph):
        left = side_level((mid < mid[i]) & (mid >= mid[i] - SIDE))
        right = side_level((mid > mid[i]) & (mid <= mid[i] + SIDE))
        if left is None and right is None:
            continue
        if left is not None and right is not None:
            if abs(left - right) > AGREE:
                held_change += 1                       # the level is moving here: the performance, leave it
                continue
            ctx = (left + right) / 2
        else:
            ctx = left if left is not None else right
        d = lev[i] - ctx
        if abs(d) > OUTLIER:
            held_big += 1
            continue
        g = -max(-cap, min(cap, k * d))
        if abs(g) < MIN_MOVE:
            continue
        if g > 0:                                       # a boost never pushes a peak past the ceiling
            pk = 20 * np.log10(np.abs(x[s * hop:e * hop]).max() + 1e-12)
            g = min(g, CEILING - pk)
            if g < MIN_MOVE:
                continue
        allp[i].update(gain_db=round(float(g), 2), why=f"{d:+.1f} dB vs its neighbours")
        moves.append(allp[i])
    return allp, dict(phrases=len(ph), leveled=len(moves), held_change=held_change, held_big=held_big)


def gain_curve(phrases, n, sr):
    """Per-sample linear gain: steady through each phrase (0 dB for the ones left alone), sliding between phrases
    through the gaps, or over 40 ms where two phrases touch. Before the first and after the last: as they are."""
    if not any(p["gain_db"] for p in phrases):
        return None
    ct, cg = [], []
    for p in phrases:
        s, e, g = p["start"], p["end"], p["gain_db"]
        if ct and s - ct[-1] < 0.04:                    # a seam: ramp across it
            ct[-1] = max(ct[-2] if len(ct) > 1 else 0.0, ct[-1] - 0.02)
            s = s + 0.02
        ct += [s, max(s, e)]
        cg += [g, g]
    ts = np.arange(n) / sr
    return 10 ** (np.interp(ts, np.maximum.accumulate(np.array(ct)), np.array(cg)) / 20)


def level_file(path, strength, backup_root, rng=None, vocal=True):
    name = os.path.basename(path)
    res = dict(file=name, changed=False, note="")
    if os.path.splitext(name)[1].lower() not in (".wav", ".wave"):
        res["note"] = "not a WAV - left alone"
        return res
    with open(path, "rb") as fh:
        buf = fh.read()
    chunks = _chunks(buf)
    f = _format(buf, chunks) if chunks else None
    data = next((c for c in chunks if c[0] == b"data"), None) if chunks else None
    if f is None or data is None:
        res["note"] = "WAV format it can't rewrite safely - left alone"
        return res
    raw = buf[data[1]:data[1] + data[2]]
    x = _decode(raw, f)
    phrases, stats = plan(x, f["sr"], strength, vocal)
    moves = [p for p in phrases if p["gain_db"]]
    res.update(stats)
    if not moves:
        res["note"] = "even already - nothing to level" if stats.get("phrases", 0) >= 3 else "too few phrases"
        return res
    gc = gain_curve(phrases, len(x), f["sr"])
    y = x * gc[:, None]
    new = _encode(y, f, rng or np.random.default_rng(0))
    new = new + raw[len(new):]
    os.makedirs(backup_root, exist_ok=True)
    keep = os.path.join(backup_root, name)
    if not os.path.exists(keep):
        shutil.copy2(path, keep)
    tmp = path + ".mixprep-tmp"
    with open(tmp, "wb") as fh:
        fh.write(buf[:data[1]] + new + buf[data[1] + len(new):])
    try:
        os.replace(tmp, path)
    except OSError:
        os.remove(tmp)
        raise
    gs = [m["gain_db"] for m in moves]
    res.update(changed=True, moves=moves, max_up=round(max(gs + [0]), 1), max_down=round(min(gs + [0]), 1))
    return res


def level_folder(folder, files, strength, tracks, roles, progress=None):
    """Level the phrases of the chosen tracks. roles: file name -> role (by name or the track list)."""
    backup_root = os.path.join(folder, BACKUP_DIR)
    out, rng = [], np.random.default_rng(0)
    pick = [p for p in files if wanted(roles.get(os.path.basename(p)), tracks)]
    for i, p in enumerate(pick):
        if progress:
            progress(f"Leveling phrases: {os.path.basename(p)} ({i + 1}/{len(pick)})", 0.12 + 0.05 * i / max(1, len(pick)))
        try:
            role = roles.get(os.path.basename(p)) or ""
            out.append(level_file(p, strength, backup_root, rng, vocal="vocal" in role or role in ("bgv", "choir")))
        except PermissionError:
            out.append(dict(file=os.path.basename(p), changed=False,
                            note="file is in use (close the song in Studio Pro) - left alone"))
        except Exception as e:
            out.append(dict(file=os.path.basename(p), changed=False, note=f"couldn't rewrite it: {e}"))
    return out


def text_lines(res, strength, tracks):
    L = [f"Phrase leveling ({strength}, {tracks}): phrases moved part of the way toward their neighbours, only in "
         f"steady passages; builds, drops and deliberate shouts or whispers left alone. Originals in "
         f"Mix Prep/Originals."]
    for r in res:
        if r.get("changed"):
            L.append(f"  {r['file']}: {r['leveled']} of {r['phrases']} phrases leveled "
                     f"({r['max_down']:+.1f} to {r['max_up']:+.1f} dB); left alone: {r['held_change']} where the "
                     f"level is moving, {r['held_big']} deliberate")
        else:
            L.append(f"  {r['file']}: {r['note']}")
    return L
