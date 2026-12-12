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
