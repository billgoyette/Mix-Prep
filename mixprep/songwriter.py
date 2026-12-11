"""Write a Mix Prep plan into a copy of a Fender Studio Pro song.

A .song is a zip. Devices/audiomixer.xml holds each channel (fader gain, pan,
polarity, inserts, sends); each insert's settings live in
Presets/Channels/<track>/<n - plug-in>.dsppreset, in the same JSON format as a
.preset's data.dsppreset. The original song is never changed: a new song is
written beside it.

The XML uses an undeclared "x:" prefix, so it is edited as text, touching only
the values that change and leaving everything else byte-for-byte.
"""
import json
import math
import os
import re
import uuid
import zipfile

from . import compressor, fatchannel, proeq

MIXER = "Devices/audiomixer.xml"


def _norm(name):
    name = os.path.splitext(os.path.basename(name))[0]
    name = re.sub(r"\(\d+\)$", "", name.strip())
    return re.sub(r"\s+", " ", name).strip().lower()


def _set_attr(tag, attr, value):
    """Set attr="value" inside one start tag (string)."""
    if re.search(rf'\b{attr}="[^"]*"', tag):
        return re.sub(rf'\b{attr}="[^"]*"', f'{attr}="{value}"', tag, count=1)
    return re.sub(r"(\s*/?>)$", f' {attr}="{value}"\\1', tag, count=1)


def _channels(xml):
    """(start, end, label) for each audio track channel block."""
    out = []
    for m in re.finditer(r"<AudioTrackChannel\b[^>]*>", xml):
        lab = re.search(r'\blabel="([^"]*)"', m.group(0))
        end = xml.find("</AudioTrackChannel>", m.end())
        if lab and end > 0:
            out.append((m.start(), end, lab.group(1)))
    return out


def _inserts(block):
    """Insert slots in a channel block: dict(start, end, name, cls, dev_uid, preset_path)."""
    slots = []
    for m in re.finditer(r'<Attributes\b[^>]*\bname="FX(\d+)"[^>]*>', block):
        # the slot ends where its presetPath string closes
        pp = re.search(r'<String x:id="presetPath" text="([^"]*)"/>', block[m.end():])
        if not pp:
            continue
        end = m.end() + pp.end()
        body = block[m.start():end]
        dev = re.search(r'<Attributes x:id="deviceData" name="([^"]*)">\s*<UID x:id="uniqueID" uid="(\{[^}]*\})"', body)
        cls = re.search(r'<Attributes x:id="classInfo"[^>]*\bname="([^"]*)"', body)
        if not dev:
            continue
        slots.append(dict(start=m.start(), end=end, slot=int(m.group(1)), name=dev.group(1),
                          cls=cls.group(1) if cls else dev.group(1), dev_uid=dev.group(2), preset_path=pp.group(1)))
    return slots


def _neutral(cls):
    if cls == "Compressor":
        return compressor.build_data(dict(threshold=0.0, ratio=1.0, knee=6.0, attack_ms=10.0, release_ms=100.0,
                                          makeup=0.0, mix=1.0))
    if cls == "Pro EQ":
        return proeq.build_data(dict(bands=[]))
    if cls == "Fat Channel":
        return fatchannel.build_data({})
    return None


def _plan_slots(r, slots):
    """Decide what goes into each insert slot of one track. Returns list of (slot, data, label, sidechain_source)."""
    fats = [s for s in slots if s["cls"] == "Fat Channel"]
    eqs = [s for s in slots if s["cls"] == "Pro EQ"]
    comps = [s for s in slots if s["cls"] == "Compressor"]
    jobs, missing = [], []
    f = r["fat"]
    fat_data = fatchannel.build_data(dict(hpf=f.get("hpf"), gate=f.get("gate"), comp=f.get("comp"),
                                          eq=[dict(b) for b in f.get("eq", [])]))
    if fats:
        jobs.append((fats[0], fat_data, f"MP {r['name']}", None))
        for s in fats[1:]:
            jobs.append((s, _neutral("Fat Channel"), "MP neutral", None))
    else:
        missing.append("Fat Channel")
    eq_plans = list(r.get("proeq", []))
    for i, s in enumerate(eqs):
        if i < len(eq_plans):
            e = eq_plans[i]
            jobs.append((s, proeq.build_data(dict(bands=e["bands"])), f"MP {r['name']} - EQ {e['kind']}", e.get("sidechain")))
        else:
            jobs.append((s, _neutral("Pro EQ"), "MP flat", None))
    if len(eq_plans) > len(eqs):
        missing.append(f"{len(eq_plans) - len(eqs)} Pro EQ")
    comp_plans = []
    if r.get("comp2"):
        comp_plans.append((r["comp2"], f"MP {r['name']} - Comp 2", None))
    for d in r.get("ducking", []):
        if d.get("comp"):
            comp_plans.append((d["comp"], f"MP {r['name']} - Duck from {d['source']}", d["source"]))
    for i, s in enumerate(comps):
        if i < len(comp_plans):
            c, label, src = comp_plans[i]
            jobs.append((s, compressor.build_data(c), label, src))
        else:
            jobs.append((s, _neutral("Compressor"), "MP off (1:1)", None))
    if len(comp_plans) > len(comps):
        missing.append(f"{len(comp_plans) - len(comps)} Compressor")
    return jobs, missing


def _send_block(dest_uid, friendly, n, indent):
    pid = "{" + str(uuid.uuid4()).upper() + "}"
    t = indent
    return (f'{t}<Attributes name="Send{n:02d}" bypass="0" prefader="1" level="1" pan="0.5">\n'
            f'{t}\t<Connection x:id="destination" objectID="{dest_uid}/AudioInput01" friendlyName="{friendly}"/>\n'
            f'{t}\t<Attributes x:id="Panner" panX1="0.5" panX2="0" panWidth="1" stereoMode="0" spatialObjectMode="0"\n'
            f'{t}\t            panMode="0" name="Panner">\n'
            f'{t}\t\t<UID x:id="uniqueID" uid="{pid}"/>\n'
            f'{t}\t</Attributes>\n'
            f'{t}</Attributes>\n')


def apply_to_song(song_path, plan, out_path=None, progress=None):
    if out_path is None:
        base, ext = os.path.splitext(song_path)
        out_path = f"{base} (Mix Prep){ext}"
    if os.path.abspath(out_path) == os.path.abspath(song_path):
        raise RuntimeError("Refusing to overwrite the original song.")
    zin = zipfile.ZipFile(song_path)
    files = {i.filename: zin.read(i.filename) for i in zin.infolist()}
    infos = {i.filename: i for i in zin.infolist()}
    raw = files[MIXER]
    bom = raw.startswith(b"\xef\xbb\xbf")
    xml = raw.decode("utf-8-sig")

    by_norm = {_norm(r["name"]): r for r in plan["tracks"]}
    pairs = {p["secondary"]: p for p in plan.get("pairs", [])}
    report = dict(matched=[], unmatched_channels=[], unmatched_tracks=[], missing=[], sidechains=[])
    edits_presets = {}
    sidechain_jobs = []   # (source track name, dest dev uid, friendly)

    # all compressor/EQ device uids in the song, to clear old sidechain sends to them
    chans = _channels(xml)
    seen = set()
    new_xml = []
    pos = 0
    for start, end, label in chans:
        r = by_norm.get(_norm(label))
        new_xml.append(xml[pos:start])
        block = xml[start:end]
        pos = end
        if not r:
            report["unmatched_channels"].append(label)
            new_xml.append(block)
            continue
        seen.add(_norm(label))
        report["matched"].append(label)
        # fader + pan on the opening tag
        head_end = block.find(">") + 1
        head = block[:head_end]
        head = _set_attr(head, "gain", repr(10 ** (r["fader_db"] / 20.0)))
        head = _set_attr(head, "pan", repr(r["pan_value"]))
        block = head + block[head_end:]
        pm = re.search(r'<Attributes x:id="Panner" panX1="[^"]*"', block)
        if pm:
            block = block[:pm.start()] + re.sub(r'panX1="[^"]*"', f'panX1="{r["pan_value"]}"', pm.group(0)) + block[pm.end():]
        # polarity for the second mic of a pair
        p = pairs.get(r["name"])
        if p and p.get("polarity", 1) < 0 and abs(p.get("corr_best", 0)) >= 0.3:
            block = re.sub(r'(<Attributes x:id="InputFX"[^>]*?)invertPhaseL="\d"', r'\1invertPhaseL="1"', block, count=1)
            block = re.sub(r'(<Attributes x:id="InputFX"[^>]*?)invertPhaseR="\d"', r'\1invertPhaseR="1"', block, count=1)
        # inserts
        slots = _inserts(block)
        jobs, missing = _plan_slots(r, slots)
        if missing:
            report["missing"].append(f"{label}: needs {', '.join(missing)} more")
        for s, data, plabel, src in sorted(jobs, key=lambda j: -j[0]["start"]):
            edits_presets[s["preset_path"]] = json.dumps(data, indent="\t").encode("utf-8")
            body = block[s["start"]:s["end"]]
            # preset name shown in the plug-in, without a link to a preset file
            body = re.sub(r'<Attributes x:id="Presets" pname="[^"]*" dirty="\d"(?:/>|>\s*<Attributes x:id="url"[^>]*/>\s*</Attributes>)',
                          f'<Attributes x:id="Presets" pname="{plabel}" dirty="1"/>', body, count=1)
            tag_end = body.find(">") + 1
            tag = re.sub(r'\s*sideChainActive="\d"', "", body[:tag_end])
            if src:
                tag = _set_attr(tag, "sideChainActive", "1")
                sidechain_jobs.append((src, s["dev_uid"], f"{label} · Inserts · {s['name']}/SC"))
            body = tag + body[tag_end:]
            block = block[:s["start"]] + body + block[s["end"]:]
        new_xml.append(block)
    new_xml.append(xml[pos:])
    xml = "".join(new_xml)

    # clear old sidechain sends to any device we just rewrote, then add the new ones
    touched = set(re.findall(r'<Attributes x:id="deviceData" name="[^"]*">\s*<UID x:id="uniqueID" uid="(\{[^}]*\})"', xml))
    for uid in touched:
        xml = re.sub(r'\s*<Attributes name="Send\d+"[^>]*>\s*<Connection x:id="destination" objectID="'
                     + re.escape(uid) + r'/AudioInput01"[^>]*/>\s*<Attributes x:id="Panner".*?</Attributes>\s*</Attributes>',
                     "", xml, flags=re.S)
    for src, uid, friendly in sidechain_jobs:
        chans = _channels(xml)
        hit = [c for c in chans if _norm(c[2]) == _norm(src)]
        if not hit:
            report["missing"].append(f"Sidechain source '{src}' not found in the song")
            continue
        start, end, label = hit[0]
        block = xml[start:end]
        sm = re.search(r'<Attributes x:id="Sends">(.*?)(\n(\t*)<Attributes x:id="Presets" pname="[^"]*" dirty="\d"/>)', block, re.S)
        if not sm:
            report["missing"].append(f"No send section on '{label}'")
            continue
        n = len(re.findall(r'<Attributes name="Send\d+"', sm.group(1))) + 1
        indent = sm.group(3)
        ins = _send_block(uid, friendly, n, indent)
        at = start + sm.start(2) + 1
        xml = xml[:at] + ins + xml[at:]
        report["sidechains"].append(f"{label} -> {friendly.split(' · ')[0]} ({friendly.split(' · ')[-1].replace('/SC', '')})")

    report["unmatched_tracks"] = [r["name"] for r in plan["tracks"] if _norm(r["name"]) not in seen]
    files[MIXER] = (b"\xef\xbb\xbf" if bom else b"") + xml.encode("utf-8")
    files.update(edits_presets)
    with zipfile.ZipFile(out_path, "w") as zout:
        for name, data in files.items():
            info = infos.get(name)
            zi = zipfile.ZipInfo(name, info.date_time if info else (2026, 1, 1, 0, 0, 0))
            zi.compress_type = info.compress_type if info else zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr if info else 0
            zout.writestr(zi, data)
    report["song"] = out_path
    return report
