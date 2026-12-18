"""Learned styles: Mix Prep measures the separated stems of records you like and keeps what it finds as a style.

Workflow: in Studio Pro, load a commercial song, Separate Stems (vocals, drums, bass, guitar, piano, other - and
lead / backing vocals with Moises), export the stems at 0 dB with nothing on Main, one folder per song (the full
song can sit in the same folder). Point "Learn a style from stems" at one song folder or at a folder of song
folders: every song is measured and added to the style, and the style is the average of all its songs.

Each style is one file, <Name>.mixstyle (JSON) in the "MixPrep Styles" folder in your home folder: every song's
measurements plus the composite. It can be copied, backed up or shared.

What is learned, per family (vocals, backing, drums, bass, guitar, piano, other):
  level against the vocal (LUFS), tone (octave balance), dynamics (level spread, how far hits stand over the
  average), stereo width; and for the song: vocal over the band (LAR), whole-mix tone.
What it changes when the style is picked:
  family levels nudged toward the style (at most 3 dB, the lead vocal never moved), the vocal-space target, and
  the whole-mix tonal target. Family tone and dynamics are reported against the style; width is learned and
  kept in the file for later use.
"""
import json
import math
import os
import re
import tempfile
import time

import numpy as np
from scipy import signal

OCT = [63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
FAMS = ["vocals", "backing", "drums", "bass", "guitar", "piano", "other"]
FAM_LABEL = {"vocals": "Vocals", "backing": "Backing vocals", "drums": "Drums", "bass": "Bass", "guitar": "Guitars",
             "piano": "Piano/keys", "other": "Other"}
AUDIO = (".wav", ".aif", ".aiff", ".flac", ".mp3", ".m4a", ".ogg")
SUFFIX = " (learned)"
MAX_NUDGE = 3.0


def style_dir():
    return os.path.join(os.path.expanduser("~"), "MixPrep Styles")


def _slug(name):
    return re.sub(r'[^\w \-]', "", name).strip() or "Style"


def style_path(name):
    return os.path.join(style_dir(), _slug(name) + ".mixstyle")


# ---------------------------------------------------------------- stems in a song folder
def classify(filename):
    """Family of a separated stem from its file name; None for something that isn't a stem name."""
    n = " " + re.sub(r"[_\-\.\(\)\[\]]+", " ", os.path.splitext(os.path.basename(filename))[0].lower()) + " "
    if re.search(r"\b(back(ing)?|bgv|bvs?|harm(ony|onies)?|choir)\b", n) and re.search(r"\b(vocals?|vox|bgv|bvs?|harm|choir)", n):
        return "backing"
    if re.search(r"\b(lead ?vocals?|lead ?vox|vocals?|vox|voice|singer)\b", n):
        return "vocals"
    if re.search(r"\b(drums?|perc|percussion|kit)\b", n):
        return "drums"
    if re.search(r"\bbass\b", n):
        return "bass"
    if re.search(r"\b(guitars?|gtrs?)\b", n):
        return "guitar"
    if re.search(r"\b(piano|keys|keyboards?)\b", n):
        return "piano"
    if re.search(r"\b(other|others|instruments?|rest|remainder|music)\b", n):
        return "other"
    return None


def _load(path):
    from .audio_io import load_audio
    x, sr = load_audio(path)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    return x, sr


def _resample_to(x, sr, to):
    if sr == to:
        return x
    g = math.gcd(int(sr), int(to))
    return signal.resample_poly(x, int(to) // g, int(sr) // g, axis=0)


def _lag(a, b, maxlag):
    """Samples to drop from the start of a so it lines up with b (an MP3 starts a little late)."""
    n = len(a) + len(b)
    f = 1 << (n - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(a, f) * np.conj(np.fft.rfft(b, f)), f)
    c = np.concatenate([c[-maxlag:], c[:maxlag + 1]])
    return int(np.argmax(c)) - maxlag


def _find_composite(items):
    """The full song among the files: the one that sums the others (an MP3's start delay is lined up first).
    Returns (index, lag in samples) or (None, 0)."""
    if len(items) < 3:
        return None, 0
    n = min(len(x) for _, x in items)
    mono = [x[:n].mean(axis=1)[::8] for _, x in items]
    total = np.sum(mono, axis=0)
    best, best_r, best_lag = None, 1.0, 0
    seg = slice(len(total) // 3, len(total) // 3 + min(len(total) // 3, 6000 * 20))
    for i, (p, _) in enumerate(items):
        rest = total - mono[i]
        lag = _lag(mono[i][seg], rest[seg], 400)
        a = mono[i][max(lag, 0):]
        b = rest[max(-lag, 0):]
        m = min(len(a), len(b))
        r = float(np.sum((a[:m] - b[:m]) ** 2) / max(np.sum(a[:m] ** 2), 1e-20))
        if r < best_r:
            best, best_r, best_lag = i, r, lag * 8
    return (best, best_lag) if best_r < 0.35 else (None, 0)


def song_folders(root):
    """The folder itself if it holds audio, else each subfolder that does (one song each)."""
    def has_audio(d):
        try:
            return any(f.lower().endswith(AUDIO) for f in os.listdir(d))
        except OSError:
            return False
    subs = [os.path.join(root, d) for d in sorted(os.listdir(root)) if os.path.isdir(os.path.join(root, d))]
    songs = [d for d in subs if has_audio(d)]
    return songs or ([root] if has_audio(root) else [])


# ---------------------------------------------------------------- measurements
def _k(x, sr):
    from .analysis import k_weighting
    y = x
    for b, a in k_weighting(sr):
        y = signal.lfilter(b, a, y, axis=0)
    return y


def _octaves(x, sr):
    """Octave-band power relative to the 1 kHz octave (dB), like the Mix balance targets."""
    f, P = signal.welch(x.mean(axis=1) if x.shape[1] == 1 else x, sr, nperseg=8192, axis=0)
    if P.ndim > 1:
        P = P.sum(axis=1)
    out = []
    for c in OCT:
        m = (f >= c / math.sqrt(2)) & (f < c * math.sqrt(2))
        out.append(10 * math.log10(max(float(P[m].sum()), 1e-30)))
    ref = out[OCT.index(1000)]
    return [round(v - ref, 2) for v in out]


def _spread(x, sr):
    """Level spread while it plays: 300 ms RMS, 90th minus 10th percentile (the same measure as a track's)."""
    m = x.mean(axis=1)
    hop, win = int(sr * 0.1), int(sr * 0.3)
    c = np.concatenate([[0.0], np.cumsum(m ** 2)])
    st = np.arange(0, max(len(m) - win, 1), hop)
    lv = 10 * np.log10((c[np.minimum(st + win, len(m))] - c[st]) / win + 1e-20)
    act = lv[lv > lv.max() - 45]
    return float(np.percentile(act, 90) - np.percentile(act, 10)) if act.size else 0.0


def _width(x):
    if x.shape[1] < 2:
        return None
    mid, side = (x[:, 0] + x[:, 1]) / 2, (x[:, 0] - x[:, 1]) / 2
    w = 10 * math.log10(max(float(np.mean(side ** 2)), 1e-20) / max(float(np.mean(mid ** 2)), 1e-20))
    return round(max(w, -40.0), 1)          # -40 = mono


def measure_stem(x, sr):
    from .analysis import integrated_lufs, hit_lufs
    lufs, _ = integrated_lufs(x, sr)
    return dict(lufs=round(lufs, 2), tone=_octaves(x, sr), spread=round(_spread(x, sr), 1),
                hits=round(hit_lufs(x, sr) - lufs, 1), width=_width(x))


def learn_song(folder, progress=None):
    files = [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.lower().endswith(AUDIO)]
    if not files:
        raise ValueError(f"No audio in {folder}")
    loaded = []
    sr0 = None
    for p in files:
        x, sr = _load(p)
        sr0 = sr0 or sr
        loaded.append((p, _resample_to(x, sr, sr0)))
    ci, lag = _find_composite(loaded)
    comp = loaded.pop(ci) if ci is not None else None
    if comp is not None and lag > 0:
        comp = (comp[0], comp[1][lag:])
    stems = {}
    for p, x in loaded:
        fam = classify(p)
        if fam is None:
            continue
        stems.setdefault(fam, []).append(x)
    if "vocals" not in stems:
        raise ValueError(f"No vocal stem found in {os.path.basename(folder)} (name it with 'vocals')")
    n = min(len(x) for xs in stems.values() for x in xs)
    fam_audio = {f: np.sum([x[:n] if x.shape[1] == max(y.shape[1] for y in xs) else np.repeat(x[:n], 2, axis=1)
                            for x in xs], axis=0) for f, xs in stems.items()}
    res = dict(song=os.path.basename(os.path.normpath(folder)), learned=time.strftime("%Y-%m-%d"),
               stems={f: len(v) for f, v in stems.items()}, full_song=os.path.basename(comp[0]) if comp else None,
               fam={})
    for f, x in fam_audio.items():
        res["fam"][f] = measure_stem(x, sr0)
    anchor = res["fam"]["vocals"]["lufs"]
    for f, m in res["fam"].items():
        m["vs_vocal"] = round(m["lufs"] - anchor, 2)
    # the whole song: tone from the full song if it's there (mastered), else the stems summed. An MP3 or AAC cuts
    # the top octave, so a lossy full song is recognised (and left out of the stems) but the tone comes from the stems
    lossy = comp is not None and os.path.splitext(comp[0])[1].lower() in (".mp3", ".m4a", ".aac", ".ogg")
    mix = comp[1][:n] if comp is not None and not lossy and len(comp[1]) >= n else np.sum([a if a.shape[1] == 2 else np.repeat(a, 2, axis=1)
                                                       for a in fam_audio.values()], axis=0)
    res["tone"] = _octaves(mix, sr0)
    # vocal over the band, measured the same way as Mix Prep's Vocal space check
    try:
        from scipy.io import wavfile
        from .vocalspace import measure_separated
        rest = np.sum([a if a.shape[1] == 2 else np.repeat(a, 2, axis=1)
                       for f, a in fam_audio.items() if f != "vocals"], axis=0)
        voc = fam_audio["vocals"]
        with tempfile.TemporaryDirectory() as td:
            pv, pr = os.path.join(td, "v.wav"), os.path.join(td, "r.wav")
            wavfile.write(pv, sr0, voc.astype(np.float32))
            wavfile.write(pr, sr0, rest.astype(np.float32))
            vs = measure_separated(pv, pr, {})
        res["lar"] = round(vs["metrics"]["lar"], 2)
        res["vocal_band"] = vs["metrics"].get("band")
    except Exception as e:
        res["lar"] = None
        res["lar_error"] = str(e)
    return res


# ---------------------------------------------------------------- the style file
def composite(songs):
    """Average of every song learned into the style (and how much they vary)."""
    def mean_sd(vals):
        vals = [v for v in vals if v is not None]
        if not vals:
            return None
        return dict(mean=round(float(np.mean(vals)), 2), sd=round(float(np.std(vals)), 2), n=len(vals))
    out = dict(songs=len(songs), fam={})
    for f in FAMS:
        rows = [s["fam"][f] for s in songs if f in s.get("fam", {})]
        if not rows:
            continue
        out["fam"][f] = dict(vs_vocal=mean_sd([r["vs_vocal"] for r in rows]),
                             spread=mean_sd([r["spread"] for r in rows]),
                             hits=mean_sd([r["hits"] for r in rows]),
                             width=mean_sd([r.get("width") for r in rows]),
                             tone=[round(float(np.mean([r["tone"][k] for r in rows])), 2) for k in range(len(OCT))])
    out["lar"] = mean_sd([s.get("lar") for s in songs])
    tones = [s["tone"] for s in songs if s.get("tone")]
    out["tone"] = [round(float(np.mean([t[k] for t in tones])), 2) for k in range(len(OCT))] if tones else None
    return out


def load(name):
    with open(style_path(name), encoding="utf-8") as fh:
        return json.load(fh)


def save(profile):
    os.makedirs(style_dir(), exist_ok=True)
    profile["composite"] = composite(profile["songs"])
    path = style_path(profile["name"])
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(profile, fh, indent=1)
    return path


def list_styles():
    """Learned style names, as the Style list shows them."""
    try:
        files = sorted(f for f in os.listdir(style_dir()) if f.endswith(".mixstyle"))
    except OSError:
        return []
    out = []
    for f in files:
        try:
            with open(os.path.join(style_dir(), f), encoding="utf-8") as fh:
                out.append(json.load(fh)["name"] + SUFFIX)
        except Exception:
            continue
    return out


def learn(root, name, base_style, progress=None):
    """Learn every song under root into the style called name (added to it if it exists).
    A song already in the style (same folder name) is measured again and replaced."""
    try:
        prof = load(name)
    except Exception:
        prof = dict(name=name, base_style=base_style, version=1, songs=[])
    if base_style:
        prof["base_style"] = base_style
    folders = song_folders(root)
    if not folders:
        raise ValueError("No audio found in that folder or its subfolders")
    done, failed = [], []
    for i, d in enumerate(folders):
        if progress:
            progress(f"Learning {os.path.basename(d)} ({i + 1} of {len(folders)})", i / len(folders))
        try:
            s = learn_song(d)
        except Exception as e:
            failed.append(f"{os.path.basename(d)}: {e}")
            continue
        prof["songs"] = [x for x in prof["songs"] if x["song"] != s["song"]] + [s]
        done.append(s["song"])
    if not prof["songs"]:
        raise ValueError("Nothing learned. " + "; ".join(failed))
    path = save(prof)
    return prof, path, done, failed


def summary_lines(prof):
    c = prof.get("composite") or composite(prof["songs"])
    L = [f"Style '{prof['name']}' (on {prof.get('base_style')}): {c['songs']} song(s)"]
    if c.get("lar"):
        L.append(f"  Vocal over the band: {c['lar']['mean']:+.1f} dB (songs vary +/-{c['lar']['sd']:.1f})")
    for f in FAMS:
        if f in c["fam"] and f != "vocals":
            v = c["fam"][f]["vs_vocal"]
            L.append(f"  {FAM_LABEL[f]}: {v['mean']:+.1f} dB against the vocals (+/-{v['sd']:.1f})")
    return L


# ---------------------------------------------------------------- using a learned style in a mix
def resolve(settings):
    """A learned style picked in the Style list: run as its base style, with the learned targets attached."""
    name = (settings or {}).get("style") or ""
    if not name.endswith(SUFFIX):
        return settings
    nm = name[: -len(SUFFIX)]
    try:
        prof = load(nm)
    except OSError:
        raise ValueError(f"The learned style '{nm}' isn't in {style_dir()} any more - pick another style")
    return dict(settings, style=prof.get("base_style") or "Pop", custom=prof.get("composite") or composite(prof["songs"]),
                custom_name=nm)


def family_of(t):
    from .roles import base_role
    role = t.role
    b = base_role(role) if role else role
    if role == "lead_vocal" or b == "lead_vocal":
        return "vocals"
    if b in ("bgv", "choir"):
        return "backing"
    fam = (getattr(t, "info", None) or {}).get("family")
    if fam == "drums":
        return "drums"
    if fam == "bass" or b == "bass":
        return "bass"
    if fam in ("guitar",) or b in ("lead_guitar", "mandolin", "banjo", "dobro", "steel"):
        return "guitar"
    if b in ("piano", "keys"):
        return "piano"
    return "other"


def _famx(t, split):
    f = family_of(t)
    return "vocals" if f == "backing" and not split else f


def _p(db):
    return 10 ** (db / 10)


def _fam_levels(tracks, recs, backing_split):
    lv = {}
    for t, r in zip(tracks, recs):
        f = _famx(t, backing_split)
        lv[f] = lv.get(f, 0.0) + _p(t.m["lufs"] + r["fader_db"])
    return {f: 10 * math.log10(v) for f, v in lv.items() if v > 0}


def apply_levels(tracks, recs, st, nudge=None):
    """Move each family toward where the learned style puts it against the vocals: at most 3 dB, and only by
    the part of the gap that's bigger than how much the style's own songs vary. The lead vocal never moves."""
    c = st.get("custom")
    if not c:
        return []
    split = "backing" in c["fam"]
    lv = _fam_levels(tracks, recs, split)
    if "vocals" not in lv:
        return []
    notes = []
    for f, val in lv.items():
        if f == "vocals" or f not in c["fam"] or not c["fam"][f].get("vs_vocal"):
            continue
        tgt = c["fam"][f]["vs_vocal"]["mean"]
        sd = c["fam"][f]["vs_vocal"]["sd"] if c["fam"][f]["vs_vocal"]["n"] > 1 else 0.0
        gap = tgt - (val - lv["vocals"])
        d = math.copysign(max(0.0, abs(gap) - min(sd, 2.0)), gap)
        d = round(max(-MAX_NUDGE, min(MAX_NUDGE, d)), 1)
        if abs(d) < 0.5:
            continue
        moved = []
        for t, r in zip(tracks, recs):
            if _famx(t, split) != f or t.role == "lead_vocal":
                continue
            from .strategy import protected
            if d < 0 and protected(t):           # Primary: the must-hear parts are never turned down
                continue
            if True:
                if nudge is not None:
                    nudge(t.name, d)
                else:
                    r["fader_db"] = round(r["fader_db"] + d, 1)
                    r.setdefault("notes", []).append(f"Fader {d:+.1f} dB toward the learned {st['custom_name']} style")
                moved.append(t.name)
        if moved:
            notes.append(f"{FAM_LABEL[f]} {d:+.1f} dB ({', '.join(moved)}): the style puts them {tgt:+.1f} dB "
                         f"against the vocals, this mix had {val - lv['vocals']:+.1f}")
    return notes


def compare(tracks, recs, st):
    """This mix's families against the learned style: level, tone, dynamics. Report only."""
    c = st.get("custom")
    if not c:
        return None
    from .mixbalance import track_band_power
    from .analysis import BAND_CENTERS
    split = "backing" in c["fam"]
    lv = _fam_levels(tracks, recs, split)
    rows = []
    bands = np.array(BAND_CENTERS)
    for f in FAMS:
        if f not in c["fam"] or f not in lv:
            continue
        members = [(t, r) for t, r in zip(tracks, recs) if _famx(t, split) == f]
        if not members:
            continue
        learned = c["fam"][f]
        notes = []
        if f != "vocals" and learned.get("vs_vocal"):
            have = lv[f] - lv.get("vocals", lv[f])
            notes.append(f"level {have:+.1f} dB vs vocals (style {learned['vs_vocal']['mean']:+.1f})")
        # tone: the family's tracks summed at their faders, octave balance against the style's
        P = np.sum([track_band_power(t, r["fader_db"]) for t, r in members], axis=0)
        oc = []
        for cc in OCT:
            m = (bands >= cc / math.sqrt(2)) & (bands < cc * math.sqrt(2))
            oc.append(10 * math.log10(max(float(P[m].sum()), 1e-30)))
        oc = np.array(oc) - oc[OCT.index(1000)]
        diff = oc - np.array(learned["tone"])
        act = [(OCT[k], float(diff[k])) for k in range(len(OCT)) if 63 <= OCT[k] <= 8000 and abs(diff[k]) >= 3.0
               and learned["tone"][k] > -30]
        act.sort(key=lambda x: -abs(x[1]))
        for hz, dd in act[:2]:
            notes.append(f"{_hz(hz)} {abs(dd):.0f} dB {'more' if dd > 0 else 'less'} than the style")
        sp = max(t.m.get("spread", 0.0) for t, _ in members)
        if learned.get("spread") and sp - learned["spread"]["mean"] >= 3.0:
            notes.append(f"moves {sp:.0f} dB, the style's {learned['spread']['mean']:.0f} (before compression)")
        rows.append((FAM_LABEL[f], "; ".join(notes) if notes else "close to the style"))
    return dict(name=st.get("custom_name"), songs=c.get("songs"), rows=rows, lar=c.get("lar"))


def _hz(hz):
    return f"{hz // 1000}k" if hz >= 1000 else f"{hz} Hz"


def text_lines(cmp, nudges):
    if not cmp:
        return []
    L = ["", f"LEARNED STYLE: {cmp['name']} (average of {cmp['songs']} song(s))"]
    for n in nudges or []:
        L.append("  Moved: " + n)
    for fam, note in cmp["rows"]:
        L.append(f"  {fam}: {note}")
    return L


def html(cmp, nudges, esc):
    if not cmp:
        return ""
    rows = "".join(f"<tr><td>{esc(f)}</td><td>{esc(n)}</td></tr>" for f, n in cmp["rows"])
    mv = "".join(f"<li>{esc(n)}</li>" for n in nudges or [])
    return (f"<h2>Learned style: {esc(cmp['name'])}</h2><p class=meta>The average of {cmp['songs']} song(s) you "
            "learned from separated stems. Family levels are moved toward it (at most 3 dB, only past how much the "
            "style's own songs vary; the lead vocal never moves); the vocal target and the whole-mix tone come from "
            "it too. Tone and dynamics are compared here - report only.</p>"
            + (f"<ul>{mv}</ul>" if mv else "<p class=meta>No family needed moving.</p>")
            + f"<table><tr><th>Family</th><th>This mix against the style</th></tr>{rows}</table>")
