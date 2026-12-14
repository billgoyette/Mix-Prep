"""Streaming master, second pass: measure an export of the mix and set the Main chain for an exact loudness.

Mix Prep can't render the mix itself, so the first pass sets the Main Compressor's makeup gain from the
stems (good to about +/- 2 dB). Export the mix from the Mix Prep song once (limiter on), point this at the
export, and it measures the real loudness, works out how much more (or less) drive the limiter needs with a
simple look-ahead limiter model, and changes only the Main Compressor's makeup gain in that song.
"""
import json
import os
import re
import zipfile

import numpy as np
from scipy.signal import lfilter, resample_poly
from scipy.ndimage import maximum_filter1d

from .analysis import integrated_lufs
from .audio_io import load_audio
from .songwriter import MIXER, _channels, _inserts, _set_xml_attrs

CEILING = -1.0
MAX_MAKEUP = 18.0


def true_peak_db(x):
    """4x oversampled peak, dBTP."""
    seg = x[: min(len(x), 48000 * 600)]
    up = resample_poly(seg, 4, 1, axis=0)
    return float(20 * np.log10(max(np.abs(up).max(), 1e-9)))


def limited(x, sr, gain_db, ceiling=CEILING):
    """x raised by gain_db through a simple look-ahead peak limiter (1.5 ms look-ahead, ~120 ms release)."""
    y = x * (10 ** (gain_db / 20))
    lin = 10 ** (ceiling / 20)
    peak = np.abs(y).max(axis=1)
    need = np.minimum(1.0, lin / np.maximum(peak, 1e-12))           # gain each sample needs
    look = max(1, int(sr * 0.0015))
    g = 1.0 - maximum_filter1d(1.0 - need, size=2 * look + 1)        # look ahead / behind
    a = np.exp(-1.0 / (sr * 0.12))
    g = 1.0 - lfilter([1 - a], [1, -a], 1.0 - g)                     # smooth recovery
    g = np.minimum(g, need)                                         # never let a peak through
    return y * g[:, None]


def measure(path):
    x, sr = load_audio(path)
    lufs, _ = integrated_lufs(x, sr)
    return x, sr, float(lufs), true_peak_db(x)


def gain_for(x, sr, target):
    """Extra gain (dB) into the limiter that brings the export to the target loudness."""
    lo, hi = -12.0, 18.0
    for _ in range(18):
        mid = (lo + hi) / 2
        l_, _ = integrated_lufs(limited(x, sr, mid), sr)
        if l_ < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def finetune(song_copy, export, target, width_tgt=None, width_from="", premaster=False):
    """Measure `export` and set the Main chain in `song_copy` (a Mix Prep song): Compressor makeup for `target`
    LUFS (None = leave loudness alone) and Binaural Pan width for `width_tgt` S/M dB (None = leave width alone)."""
    from .stereo import measure_image, plan_width
    x, sr, lufs, tp = measure(export)
    img = measure_image(x, sr)
    if target is None:
        target_ = lufs
    else:
        target_ = target
    # use the loudest 3 minutes to keep it quick on long songs
    if len(x) > sr * 180:
        hop = sr * 10
        lv = [float((x[k:k + hop] ** 2).mean()) for k in range(0, len(x) - hop, hop)]
        k0 = int(np.argmax(np.convolve(lv, np.ones(18), "valid"))) * hop
        part = x[k0:k0 + sr * 180]
        off = integrated_lufs(part, sr)[0] - lufs     # the part is louder than the whole song by this much
        g = gain_for(part, sr, target_ + off) if target is not None else 0.0
    else:
        g = gain_for(x, sr, target_) if target is not None else 0.0
    with zipfile.ZipFile(song_copy) as zin:
        infos = zin.infolist()
        files = {i.filename: zin.read(i.filename) for i in infos}
    xml = files[MIXER].decode("utf-8-sig")
    mains = [c for c in _channels(xml, "AudioOutputChannel") if c[2].strip().lower() == "main"]
    if not mains:
        raise RuntimeError("That song has no Main channel.")
    start, end, _ = mains[0]
    slots = _inserts(xml[start:end])
    old = new = 0.0
    pm = None
    if premaster:
        # no limiter: one gain for both goals - -18 LUFS or peaks at -6 dBTP, whichever comes first
        from .strategy import PREMASTER_LUFS, PREMASTER_PEAK
        g_l, g_p = PREMASTER_LUFS - lufs, PREMASTER_PEAK - tp
        gm = min(g_l, g_p)
        he = xml.find(">", start) + 1
        head = xml[start:he]
        m = re.search(r'\bgain="([^"]+)"', head)
        cur = 20 * np.log10(max(float(m.group(1)), 1e-6)) if m else 0.0
        newg = max(-40.0, min(12.0, cur + gm))
        head = re.sub(r'\bgain="[^"]*"', f'gain="{10 ** (newg / 20.0)!r}"', head) if m else \
            head.replace("<AudioOutputChannel", f'<AudioOutputChannel gain="{10 ** (newg / 20.0)!r}"', 1)
        xml = xml[:start] + head + xml[he:]
        end += len(head) - (he - start)
        files[MIXER] = (b"\xef\xbb\xbf" if files[MIXER].startswith(b"\xef\xbb\xbf") else b"") + xml.encode("utf-8")
        new_l, new_p = lufs + (newg - cur), tp + (newg - cur)
        note = ""
        if new_l < -23:
            note = (f"Peaks set the level: the mix ends up at {new_l:.1f} LUFS, under the usual -23..-18 range - "
                    f"it's very peaky (often the drums); a little peak control on the kick/snare would let it sit "
                    f"louder.")
        pm = dict(main_before=round(cur, 1), main_after=round(newg, 1), lufs_after=round(new_l, 1),
                  peak_after=round(new_p, 1), limited_by="peaks" if g_p < g_l else "loudness", note=note)
        target = None
    if target is not None:
        comps = [s for s in slots if s["cls"] == "Compressor"]
        if not comps or comps[0]["preset_path"] not in files:
            raise RuntimeError("Main has no Compressor insert - run Mix Prep with Master on first.")
        path = comps[0]["preset_path"]
        try:
            data = json.loads(files[path].decode("utf-8-sig"))
            p = data["parameters"]["studiocomp"]
        except (ValueError, KeyError):
            raise RuntimeError("Couldn't read the Main Compressor's settings in that song (was it saved in a newer "
                               "Studio Pro format?) - run Mix Prep with Master on again, then fine-tune.")
        old = float(p.get("gain", 0.0))
        new = round(max(0.0, min(MAX_MAKEUP, old + g)), 1)
        p["gain"] = new
        files[path] = json.dumps(data, indent="\t").encode("utf-8")
    # stereo width: Binaural Pan on Main ("stereowidth" in %); the export already carries its current width
    width = dict(measured=img, target=width_tgt, target_from=width_from, set=None, notes=[])
    if width_tgt is not None:
        bps = [s for s in slots if s["cls"] == "Binaural Pan"]
        cur = 100.0
        if bps and bps[0]["preset_path"] in files:
            t = files[bps[0]["preset_path"]].decode("utf-8-sig")
            m = re.search(r'stereowidth="([\d.]+)"', t)
            cur = float(m.group(1)) if m else 100.0
        w, notes = plan_width(img, width_tgt)
        new_w = int(round(max(50, min(150, cur * w / 100.0)) / 5) * 5)
        width.update(notes=notes, current=cur)
        if not bps or bps[0]["preset_path"] not in files:
            if w != 100:
                width["notes"].append(f"Add Binaural Pan to Main (before the Limiter) and fine-tune again: it would "
                                      f"be set to {w}%.")
        else:
            files[bps[0]["preset_path"]] = b"\xef\xbb\xbf" + _set_xml_attrs(
                t, dict(stereowidth=f"{new_w}", monomode="0")).encode("utf-8")
            width["set"] = new_w
    lims = [s for s in slots if s["cls"] == "Limiter"]
    if lims and lims[0]["preset_path"] in files and target is not None:
        t = files[lims[0]["preset_path"]].decode("utf-8-sig")
        files[lims[0]["preset_path"]] = b"\xef\xbb\xbf" + _set_xml_attrs(
            t, dict(ceiling="-1", highqual="1", thresholdrel="0")).encode("utf-8")
    tmp = song_copy + ".mixprep-tmp"
    with zipfile.ZipFile(tmp, "w") as zout:
        for i in infos:
            zi = zipfile.ZipInfo(i.filename, i.date_time)
            zi.compress_type, zi.external_attr = i.compress_type, i.external_attr
            zout.writestr(zi, files[i.filename])
    os.replace(tmp, song_copy)
    short = (old + g) - new
    return dict(export_lufs=round(lufs, 1), export_tp=round(tp, 1), target=target, premaster=pm, change=round(new - old, 1),
                makeup_before=old, makeup_after=new, limiter=bool(lims), width=width,
                note=(f"Makeup stops at +{MAX_MAKEUP:.0f} dB, {short:.1f} dB short: raise the mix level first."
                      if short > 0.5 else ""))


def find_song_copy(song):
    """The Mix Prep copy of a song (the song itself if it already is one)."""
    if re.search(r"\(Mix Prep\)\.song$", song, re.I):
        return song
    base, ext = os.path.splitext(song)
    cand = f"{base} (Mix Prep){ext}"
    return cand if os.path.isfile(cand) else None
