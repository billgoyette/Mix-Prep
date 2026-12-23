"""Studio Pro volume-lane envelopes (Envelopes/<track>/Volume.envelopex inside the .song).

The file is UBJSON: {"events": [{"start": <beats>, "value": <0..1>}, ...]}; a point may also carry
"curveType" (2 = curved) and "bend". Times are in quarter-note beats on the song's tempo map.
"""
import re
import struct


# Volume lane value (0..1) = linear gain relative to the fader's +10 dB top: value = 10^((dB - 10) / 20).
# Calibrated against points drawn in Studio Pro: +6 dB = 0.631, 0 dB = 0.316, -6 = 0.158, -12 = 0.079, -24 = 0.020.
def vol_value(db):
    return float(min(1.0, 10 ** ((db - 10.0) / 20.0)))


def _key(k):
    b = k.encode("utf-8")
    return b"i" + struct.pack(">b", len(b)) + b


def encode(points):
    """points: [(beats, value)] -> envelope file bytes."""
    out = b"{" + _key("events") + b"["
    for t, v in points:
        out += b"{" + _key("start") + b"D" + struct.pack(">d", float(t)) + _key("value") + b"D" + \
            struct.pack(">d", float(v)) + b"}"
    return out + b"]}"


def decode(data):
    """Just the start/value pairs (enough to read points back)."""
    return [(struct.unpack(">d", m.group(1))[0], struct.unpack(">d", m.group(2))[0])
            for m in re.finditer(rb"i\x05startD(.{8})i\x05valueD(.{8})", data, re.S)]


def tempo_map(song_xml):
    """[(start_beat, seconds_per_beat)] from the song's TempoMap (start in beats)."""
    segs = []
    for m in re.finditer(r"<TempoMapSegment\b[^>]*>", song_xml):
        tag = m.group(0)
        st = re.search(r'\bstart="([^"]+)"', tag)
        tp = re.search(r'\btempo="([^"]+)"', tag)
        if tp:
            segs.append((float(st.group(1)) if st else 0.0, float(tp.group(1))))
    return sorted(segs) or [(0.0, 0.5)]


def sec_to_beats(sec, segs):
    """Seconds -> beats through a piecewise-constant tempo map."""
    beats, t0 = 0.0, 0.0
    for k, (b_start, spb) in enumerate(segs):
        b_end = segs[k + 1][0] if k + 1 < len(segs) else float("inf")
        seg_sec = (b_end - b_start) * spb
        if sec <= t0 + seg_sec:
            return b_start + (sec - t0) / spb
        t0 += seg_sec
        beats = b_end
    return beats


def beats_to_sec(beats, segs):
    """Beats -> seconds through a piecewise-constant tempo map."""
    t = 0.0
    for k, (b_start, spb) in enumerate(segs):
        b_end = segs[k + 1][0] if k + 1 < len(segs) else float("inf")
        if beats <= b_end:
            return t + (beats - b_start) * spb
        t += (b_end - b_start) * spb
    return t


SECTION_KINDS = [("pre", r"pre.?chorus|pre\b|lift|build"), ("chorus", r"chorus|refrain|hook|chrs|cho\b"),
                 ("verse", r"verse|vrs|\bv\d"), ("bridge", r"bridge|middle ?8"), ("intro", r"intro"),
                 ("outro", r"outro|ending|end\b|coda|tag"), ("solo", r"solo|instrumental|inst\b|break|interlude|turnaround")]


def section_kind(name):
    import re as _re
    n = name.lower()
    for kind, pat in SECTION_KINDS:
        if _re.search(pat, n):
            return kind
    return ""


def arranger_sections(song_path):
    """[(name, kind, start_s, end_s)] from the song's Arranger Track, or [] if it has none."""
    import zipfile
    try:
        with zipfile.ZipFile(song_path) as z:
            sx = z.read("Song/song.xml").decode("utf-8-sig")
    except Exception:
        return []
    m = re.search(r"<ArrangerTrack\b.*?</ArrangerTrack>", sx, re.S)
    if not m:
        return []
    segs = tempo_map(sx)
    out = []
    for e in re.finditer(r"<ArrangerEvent\b[^>]*>", m.group(0)):
        tag = e.group(0)
        st = re.search(r'\bstart="([^"]+)"', tag)
        ln = re.search(r'\blength="([^"]+)"', tag)
        nm = re.search(r'\bname="([^"]*)"', tag)
        if not ln:
            continue
        b0 = float(st.group(1)) if st else 0.0
        name = nm.group(1) if nm else "Section"
        tf = re.search(r'\btimeFormat="(\d+)"', tag)
        if tf and tf.group(1) == "0":        # timeFormat 0: start and length in seconds
            out.append((name, section_kind(name), b0, b0 + float(ln.group(1))))
        else:                                # timeFormat 2 (the usual): in beats
            b1 = b0 + float(ln.group(1))
            out.append((name, section_kind(name), beats_to_sec(b0, segs), beats_to_sec(b1, segs)))
    return sorted(out, key=lambda x: x[2])


def timeline_events(song_path):
    """How each audio file is used on the song's timeline: {file name (lower case): dict(track, muted, clips)}.
    clips = [dict(start, length, offset, fade_in, fade_out, muted)] in seconds - start = where it sits in the song,
    offset = where in the file it starts. An event's start, length, offset and fades are all in seconds with
    timeFormat 0 (a clip on a track that follows seconds) and all in beats with timeFormat 2 (the usual)."""
    import os
    import zipfile
    from urllib.parse import unquote
    try:
        with zipfile.ZipFile(song_path) as z:
            sx = z.read("Song/song.xml").decode("utf-8-sig")
            mp = z.read("Song/mediapool.xml").decode("utf-8-sig")
    except Exception:
        return {}
    segs = tempo_map(sx)
    files = {}
    for m in re.finditer(r'<AudioClip\b[^>]*mediaID="(\{[^"]+\})"[^>]*>.*?<Url\b[^>]*url="([^"]+)"', mp, re.S):
        files[m.group(1)] = os.path.basename(unquote(m.group(2))).lower()

    def num(tag, k, default=0.0):
        v = re.search(r'\b' + re.escape(k) + r'="([^"]+)"', tag)
        try:
            return float(v.group(1)) if v else default
        except ValueError:
            return default
    out = {}
    for tm in re.finditer(r"(<MediaTrack\b[^>]*>)(.*?)</MediaTrack>", sx, re.S):
        head, body = tm.group(1), tm.group(2)
        if 'mediaType="Audio"' not in head:
            continue
        name = (re.search(r'\bname="([^"]*)"', head) or [None, ""])[1]
        tmuted = bool(re.search(r'\bmute="1"', head))
        for em in re.finditer(r"<AudioEvent\b([^>]*?)(/>|>(.*?)</AudioEvent>)", body, re.S):
            tag, inner = em.group(1), em.group(3) or ""
            cid = (re.search(r'clipID="(\{[^"]+\})"', tag) or [None, None])[1]
            f = files.get(cid)
            if not f:
                continue
            fmt = int(num(tag, "timeFormat", 0))
            b0 = num(tag, "start")
            if fmt == 2:
                s0 = beats_to_sec(b0, segs)
            else:                       # seconds already - reading it as beats put moved clips in the wrong place
                s0 = b0

            def dur(v):
                return v if fmt != 2 else beats_to_sec(b0 + v, segs) - s0
            fi = num(inner, "fadeIn.length") if "fadeIn.length" in inner else 0.0
            fo = num(inner, "fadeOut.length") if "fadeOut.length" in inner else 0.0
            clip = dict(start=s0, length=dur(num(tag, "length")), offset=dur(num(tag, "offset")),
                        fade_in=dur(fi), fade_out=dur(fo), muted=bool(re.search(r'\bmute="1"', tag)))
            e = out.setdefault(f, dict(track=name, muted=tmuted, clips=[]))
            e["clips"].append(clip)
    for e in out.values():
        e["clips"].sort(key=lambda c: c["start"])
    return out


def edited(entry, file_seconds):
    """True when the timeline uses the file differently from 'the whole file from the top of the song'."""
    c = [x for x in entry["clips"] if not x["muted"]]
    if entry["muted"] or len(c) != 1:
        return True
    c = c[0]
    return (c["start"] > 0.05 or c["offset"] > 0.05 or c["fade_in"] > 0.01 or c["fade_out"] > 0.01
            or c["length"] < file_seconds - 0.25)


def render_timeline(x, sr, clips):
    """The file as it plays on the timeline: each clip at its place, trimmed and faded; silence elsewhere."""
    import numpy as np
    live = [c for c in clips if not c["muted"]]
    if not live:
        return np.zeros((0, x.shape[1]), x.dtype)
    end = max(c["start"] + c["length"] for c in live)
    y = np.zeros((int(round(end * sr)) + 1, x.shape[1]), dtype=np.float32)
    for c in live:
        a = int(round(c["offset"] * sr))
        n = min(int(round(c["length"] * sr)), max(len(x) - a, 0))
        if n <= 0:
            continue
        seg = x[a:a + n].astype(np.float32)
        g = np.ones(n, np.float32)
        fi, fo = int(c["fade_in"] * sr), int(c["fade_out"] * sr)
        if fi > 0:
            k = min(fi, n)
            g[:k] = np.linspace(0, 1, fi, endpoint=False, dtype=np.float32)[:k]
        if fo > 0:
            k = min(fo, n)
            g[n - k:] = np.minimum(g[n - k:], np.linspace(1, 0, fo, dtype=np.float32)[-k:])
        d = int(round(c["start"] * sr))
        y[d:d + n] += seg * g[:, None]
    return y
