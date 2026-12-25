"""Vocal Strip (Bill's all-in-one vocal VST3) on the lead vocal: Mix Prep writes its plan into the strip.

Studio Pro keeps the strip's state in Presets/Channels/<channel>/<n> - Vocal Strip.vstpreset: a VST3 preset file
('VST3', version, 32-char class ID, offset of the chunk list) whose 'Comp' chunk is the plug-in's own state. That
is JUCE's copyXmlToBinary block ('VC2!', uint32 length, the parameter XML) followed by JUCE's private data, which
is kept exactly as it was. Each parameter is <PARAM id=".." value=".."/> in real units (Hz, dB, ms, 0-1).

Mix Prep sets the stock plug-ins as usual and writes the same starting point into the strip, bypassed, so you
can switch between the two and tweak: HPF, Comp 1 (the Fat Channel compressor's numbers), the five EQ bands (Body
low shelf, Low-Mid, Mid and Presence bells, Air high shelf), the de-esser, Comp 2. Its Exciter, Doubler, Delay,
Slapback and Reverb start off - colour stays on the Exciter and Double sends and the space on the shared Reverb
and Delay channels, which play whichever chain is on. Mic, mic correction,
gate, voice and style are left as you set them. Level matching: the strip's compressors add their own makeup
(the reduction a -12 dBFS signal would get) and listen to peaks (Comp 1) or a 10 ms RMS (Comp 2), where Mix
Prep's numbers are for the stock plug-ins on a 300 ms level - so the thresholds are raised by how far this
track's peaks / fast RMS sit over that level, and the Gain knobs take back the automatic makeup (anything past
their +/-12 dB goes on Output), so both chains come out at about the same level.
"""
import math
import re
import struct

NAME = "Vocal Strip"
CHAINS = ["Both (Vocal Strip bypassed)", "Vocal Strip", "Stock plug-ins only"]
# slot: (low Hz, high Hz)
EQ_SLOTS = {"lmid": (150, 1000), "mid": (400, 3000), "pres": (1500, 8000)}


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


KNEE = 6.0      # Vocal Strip's compressors: 6 dB soft knee, automatic makeup for a signal at -12 dBFS


def _static(in_db, thr, ratio):
    over, slope = in_db - thr, 1.0 - 1.0 / max(1.0, ratio)
    if over <= -KNEE / 2:
        return 0.0
    if over >= KNEE / 2:
        return over * slope
    return slope * (over + KNEE / 2) ** 2 / (2 * KNEE)


def _match_gain(stock_makeup, thr, ratio, mix, gr):
    """The strip's Gain so its level matches the stock compressor's: the strip adds its own makeup (the reduction
    a -12 dBFS signal would get), the stock one only the makeup it's given. Worked out at the planned reduction."""
    auto = _static(-12.0, thr, ratio)
    stock = mix * 10 ** ((stock_makeup - gr) / 20) + (1 - mix)
    strip = mix * 10 ** ((auto - gr) / 20) + (1 - mix)
    return 20 * math.log10(max(stock, 1e-6) / max(strip, 1e-6))


def plan_params(r, active=False):
    """(params, leftover Pro EQ plans, notes) for a vocal's plan r. active: the strip does the work (its own
    exciter and doubler, from the Color setting, in place of the Exciter and Double sends)."""
    p, notes = {}, []
    f = r.get("fat", {})
    if f.get("hpf"):
        p["hpf"] = _clamp(float(f["hpf"]), 20, 300)
    crest = r.get("crest") or {}
    spill = 0.0                           # gain the strip's Gain knobs can't reach goes on its Output
    c = f.get("comp")
    if c:
        # Comp 1 in the strip listens to peaks; Mix Prep's threshold is set on a 300 ms level. Raise it by how far
        # this track's peaks sit over that level (60% - the attack lets the shortest peaks through)
        thr = _clamp(c["threshold"] + 0.6 * crest.get("peak", 0.0), -50, 0)
        ratio = _clamp(c["ratio"], 1, 20)
        g = _match_gain(c.get("gain", 0.0), thr, ratio, 1.0, c.get("gr", 3.0))
        p.update(c1thr=round(thr, 1), c1ratio=ratio, c1att=_clamp(c["attack"] * 1000, 0.1, 50),
                 c1rel=_clamp(c["release"] * 1000, 10, 1000), c1gain=round(_clamp(g, -12, 12), 1), c1mix=1.0)
        spill += g - p["c1gain"]
    else:
        p.update(c1ratio=1.0, c1gain=0.0)
    # EQ: the Fat Channel bands plus the static bands of the Pro EQ 'Fix'
    static = [dict(b) for b in f.get("eq", [])]
    left = []
    for e in r.get("proeq", []):
        keep = []
        for b in e["bands"]:
            if not b.get("dynamic") and e.get("kind") == "Fix":
                static.append(dict(b))
            elif b.get("dynamic") and "De-ess" in b.get("why", "") and "dsfreq" not in p:
                p.update(dsfreq=_clamp(b["freq"], 3000, 12000), dsthr=_clamp(b.get("threshold", -30), -50, 0),
                         dsrange=_clamp(abs(b.get("range", -8)), 0, 20))
            else:
                keep.append(b)
        if keep:
            left.append(dict(e, bands=keep))
    used, extra = set(), []
    for b in sorted(static, key=lambda b: b["freq"]):
        g = _clamp(b["gain"], -12, 12)
        if b.get("shelf") and b["freq"] < 1000 and "body" not in used:
            p.update(body=g, bodyfreq=_clamp(b["freq"], 60, 400)); used.add("body"); continue
        if b.get("shelf") and b["freq"] >= 1000 and "air" not in used:
            p.update(air=g, airfreq=_clamp(b["freq"], 6000, 16000)); used.add("air"); continue
        for s in ("lmid", "mid", "pres"):          # the lowest free band that reaches this frequency
            lo, hi = EQ_SLOTS[s]
            if s not in used and lo <= b["freq"] <= hi:
                p.update({s: g, s + "freq": b["freq"], s + "q": _clamp(b.get("q", 1.0), 0.4, 6.0)})
                used.add(s)
                break
        else:
            extra.append(b)
    for s in ("body", "lmid", "mid", "pres", "air"):
        if s not in used:
            p[s] = 0.0
    if extra:
        notes.append(f"{len(extra)} EQ move(s) didn't fit the strip's five bands - left in the Pro EQ")
        left.insert(0, dict(kind="Fix", sidechain=None, preset=f"MP {r['name']} - EQ Fix",
                            bands=[dict(b, dynamic=False) for b in extra]))
    c2 = r.get("comp2")
    if c2:
        # Comp 2 in the strip is a 10 ms RMS: raise the threshold by how far that sits over the 300 ms level
        thr = _clamp(c2["threshold"] + crest.get("rms10", 0.0), -50, 0)
        ratio, mix = _clamp(c2["ratio"], 1, 20), _clamp(c2.get("mix", 1.0), 0, 1)
        g = _match_gain(c2.get("makeup", 0.0), thr, ratio, mix, 2.0)
        p.update(c2thr=round(thr, 1), c2ratio=ratio, c2att=_clamp(c2["attack_ms"], 0.1, 100),
                 c2rel=_clamp(c2["release_ms"], 10, 2000), c2gain=round(_clamp(g, -12, 12), 1), c2mix=mix)
        spill += g - p["c2gain"]
    else:
        p.update(c2ratio=1.0, c2gain=0.0)
    # colour stays on the Exciter and Double sends (they play whichever chain is on), so the strip's own exciter
    # and doubler start off - switch them on by ear if you want the strip to do it instead
    p.update(excon=0.0, dblon=0.0)
    if active:
        sends = {x["fx"]: x for x in r.get("sends", [])}
        if "Exciter" in sends:
            p.update(excon=1.0, excamt=round(_clamp(0.2 + (sends["Exciter"]["level_db"] + 23) * 0.0125, 0.1, 0.5), 2))
        if "Double" in sends:
            p.update(dblon=1.0, dblmix=round(_clamp(0.25 + (sends["Double"]["level_db"] + 26) * 0.012, 0.15, 0.6), 2))
    p.update(dlyon=0.0, slapon=0.0, revon=0.0, input=0.0, output=round(_clamp(spill, -18, 18), 1))
    return p, left, notes


def _split(data):
    if data[:4] != b"VST3":
        raise ValueError("not a VST3 preset")
    list_at = struct.unpack("<q", data[40:48])[0]
    if data[list_at:list_at + 4] != b"List":
        raise ValueError("no chunk list")
    n = struct.unpack("<i", data[list_at + 4:list_at + 8])[0]
    chunks = []
    for i in range(n):
        e = data[list_at + 8 + i * 20:list_at + 28 + i * 20]
        off, size = struct.unpack("<qq", e[4:20])
        chunks.append((e[:4], data[off:off + size]))
    return data[:40], chunks


def _join(head, chunks):
    out = bytearray(head) + b"\0" * 8
    table = []
    for cid, body in chunks:
        table.append((cid, len(out), len(body)))
        out += body
    list_at = len(out)
    out += b"List" + struct.pack("<i", len(table))
    for cid, off, size in table:
        out += cid + struct.pack("<qq", off, size)
    out[40:48] = struct.pack("<q", list_at)
    return bytes(out)


def read_params(data):
    head, chunks = _split(data)
    comp = dict(chunks)[b"Comp"]
    m = re.search(rb"<STATE.*?</STATE>", comp, re.S)
    return {k.decode(): float(v) for k, v in re.findall(rb'<PARAM id="(\w+)" value="([^"]*)"', m.group(0))}


def write(data, params):
    """New .vstpreset bytes with these parameter values (others kept)."""
    head, chunks = _split(data)
    out = []
    for cid, body in chunks:
        if cid == b"Comp":
            if body[:4] != b"VC2!":
                raise ValueError("unexpected Vocal Strip state")
            m = re.search(rb"<\?xml.*?</STATE>", body, re.S)
            x = m.group(0).decode("utf-8")
            for k, v in params.items():
                x, n = re.subn(rf'(<PARAM id="{k}" value=")[^"]*(")', rf"\g<1>{float(v):.6g}\g<2>", x)
                if not n:
                    x = x.replace("</STATE>", f'<PARAM id="{k}" value="{float(v):.6g}"/></STATE>')
            nb = x.encode("utf-8")
            delta = len(nb) - (m.end() - m.start())
            size = struct.unpack("<I", body[4:8])[0] + delta
            body = body[:4] + struct.pack("<I", size) + body[8:m.start()] + nb + body[m.end():]
        out.append((cid, body))
    return _join(head, out)


def describe(p):
    eq = ", ".join(f"{n} {p[k]:+.1f} dB @ {p.get(k + 'freq', 0):.0f} Hz" for k, n in
                   (("body", "Body"), ("lmid", "Low-mid"), ("mid", "Mid"), ("pres", "Presence"), ("air", "Air"))
                   if abs(p.get(k, 0)) >= 0.1)
    s = [f"HPF {p.get('hpf', 0):.0f} Hz" if p.get("hpf") else ""]
    if p.get("c1ratio", 1) > 1:
        s.append(f"Comp 1 {p['c1thr']:.1f} dB {p['c1ratio']:g}:1 {p['c1att']:.0f}/{p['c1rel']:.0f} ms")
    if eq:
        s.append(f"EQ {eq}")
    if "dsfreq" in p:
        s.append(f"de-ess {p['dsfreq'] / 1000:.1f} kHz, range {p['dsrange']:.0f} dB")
    if p.get("c2ratio", 1) > 1:
        s.append(f"Comp 2 {p['c2thr']:.1f} dB {p['c2ratio']:g}:1, mix {p['c2mix'] * 100:.0f}%")
    if p.get("excon"):
        s.append(f"exciter {p['excamt'] * 100:.0f}%")
    if p.get("dblon"):
        s.append(f"doubler {p['dblmix'] * 100:.0f}%")
    s.append("its delay, slap and reverb off (the shared Reverb and Delay channels do the space)")
    return "; ".join(x for x in s if x)
