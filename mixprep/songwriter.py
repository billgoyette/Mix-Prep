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
import struct
import uuid
import zipfile

from . import vocalstrip, compressor, fatchannel, proeq

MIXER = "Devices/audiomixer.xml"


MAIN_LOWCUT = 40.0         # Hz, on the Main Pro EQ: below the lowest kick and bass notes that matter

def _norm(name):
    name = os.path.splitext(os.path.basename(name))[0]
    name = re.sub(r"\(\d+\)$", "", name.strip())
    return re.sub(r"[\s_]+", " ", name).strip().lower()


def _set_attr(tag, attr, value):
    """Set attr="value" inside one start tag (string)."""
    if re.search(rf'\b{attr}="[^"]*"', tag):
        return re.sub(rf'\b{attr}="[^"]*"', f'{attr}="{value}"', tag, count=1)
    return re.sub(r"(\s*/?>)$", f' {attr}="{value}"\\1', tag, count=1)


def _channels(xml, kind="AudioTrackChannel"):
    """(start, end, label) for each channel block of one kind."""
    out = []
    for m in re.finditer(rf"<{kind}\b[^>]*>", xml):
        lab = re.search(r'\blabel="([^"]*)"', m.group(0))
        end = xml.find(f"</{kind}>", m.end())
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


# other names people give the FX channels -> the name Mix Prep plans with
FX_ALIASES = {
    "doubler": "double", "vocaldouble": "double", "vocaldoubler": "double", "dbl": "double", "adt": "double",
    "excite": "exciter", "vocalexciter": "exciter", "air": "exciter", "aural": "exciter",
    "grit": "bassgrit", "bassdist": "bassgrit", "bassdistortion": "bassgrit", "bassdrive": "bassgrit",
    "throws": "throw", "vocalthrow": "throw", "throwdelay": "throw",
    "verba": "reverba", "verbb": "reverbb", "plate": "reverba", "hall": "reverbb", "room": "reverbb",
    "dlya": "delaya", "dlyb": "delayb",
    "blendverb": "blend", "blendreverb": "blend", "blendroom": "blend", "ambience": "blend", "ambiance": "blend",
    "glue": "blend", "glueverb": "blend",
}


def _fxkey(name):
    k = re.sub(r"[^a-z0-9]", "", name.lower())
    return FX_ALIASES.get(k, k)


def _set_xml_attrs(text, values):
    for k, v in values.items():
        text = re.sub(rf'\b{k}="[^"]*"', f'{k}="{v}"', text, count=1)
    return text


def _fx_state(old, cls, params):
    """New .fxpreset text for Mixverb / Beat Delay, based on the song's own state file."""
    if cls == "Mixverb" and params["kind"] == "reverb":
        return _set_xml_attrs(old, dict(predelay=f"{params['predelay']:.4f}", size=f"{params['size']:.3f}",
                                        damp=f"{params['damp']:.3f}", width="1", mix="1", gateactive="0"))
    if cls == "Room Reverb" and params.get("room"):
        rm = params["room"]
        out = old
        for k, v in (("roomtype", rm["type"]), ("roomsize", rm["size"]), ("damping", rm["damp"])):
            out, n = re.subn(r'(\b%s=")[^"]*(")' % k, r'\g<1>%s\g<2>' % v, out, count=1)
            if not n:
                return None
        return out
    if cls == "Studio Verb" and params["kind"] == "reverb":
        import json as _json
        d = _json.loads(old)
        a = d.get("parameters", {}).get("algoreverb")
        if a is None:
            return None
        # Time (what you hear) = Size x Decay: aim Time at the song's decay and keep your Decay % (its character)
        rate = float(a.get("decayrate") or 1.0) or 1.0
        a["roomsize"] = round(float(params.get("decay", params["size"] * 3.0)) / rate, 3)
        a["damping"] = round(float(params["damp"]), 3)                   # -1..1; positive darkens the tail
        a["predelaytime"] = round(float(params["predelay"]), 4)          # seconds
        a["predelaysync"] = 0.0
        a["mixwetdry"] = 1.0
        return _json.dumps(d, indent="\t")
    if cls == "Beat Delay" and params["kind"] == "delay":
        return _set_xml_attrs(old, dict(beatsnu=f"{params['beats']:.4f}", feedback=f"{params['feedback']:g}",
                                        locut=f"{params['locut']:g}", hicut=f"{params['hicut']:g}", mix="100"))
    return None


def _fx_send_block(dest_uid, friendly, n, level, indent):
    pid = "{" + str(uuid.uuid4()).upper() + "}"
    t = indent
    return (f'{t}<Attributes name="Send{n:02d}" bypass="0" prefader="0" level="{level!r}" pan="0.5">\n'
            f'{t}\t<Connection x:id="destination" objectID="{dest_uid}/Input" friendlyName="{friendly}"/>\n'
            f'{t}\t<Attributes x:id="Panner" panX1="0.5" panX2="0" panWidth="1" stereoMode="0" spatialObjectMode="0"\n'
            f'{t}\t            panMode="0" name="Panner">\n'
            f'{t}\t\t<UID x:id="uniqueID" uid="{pid}"/>\n'
            f'{t}\t</Attributes>\n'
            f'{t}</Attributes>\n')


def _add_send(xml, channel_label, block_text_fn):
    chans = _channels(xml)
    hit = [c for c in chans if _norm(c[2]) == _norm(channel_label)]
    if not hit:
        return xml, False
    start, end, label = hit[0]
    block = xml[start:end]
    sm = re.search(r'<Attributes x:id="Sends">(.*?)(\n(\t*)<Attributes x:id="Presets" pname="[^"]*" dirty="\d"/>)', block, re.S)
    if not sm:
        return xml, False
    n = len(re.findall(r'<Attributes name="Send\d+"', sm.group(1))) + 1
    ins = block_text_fn(n, sm.group(3))
    at = start + sm.start(2) + 1
    return xml[:at] + ins + xml[at:], True


_REVERBS = ("Mixverb", "Studio Verb", "Room Reverb", "Open Air", "Room Reverb 2")


def _is_reverb(slot, block):
    head = block[slot["start"]:slot["end"]]
    return slot["cls"] in _REVERBS or "Reverb" in (re.search(r'subCategory="([^"]*)"', head) or [None, ""])[1]


def _is_bypassed(block, slot):
    return 'bypass="1"' in block[slot["start"]:block.index(">", slot["start"])]


def _bypass(block, slot, on):
    """Switch an insert slot's bypass in its opening tag."""
    tag_end = block.index(">", slot["start"])
    tag = block[slot["start"]:tag_end]
    tag = re.sub(r'\s+bypass="\d"', "", tag) + (' bypass="1"' if on else "")
    return block[:slot["start"]] + tag + block[tag_end:]


def _set_all_reverbs(block, files, f):
    """Set every Mixverb and Studio Verb on the channel for this song - the bypassed ones too, so switching between
    them in Studio Pro compares like with like. Returns the names set."""
    done = []
    for s_ in _inserts(block):
        if s_["cls"] in ("Mixverb", "Studio Verb") and s_["preset_path"] in files and f.get("params"):
            new = _fx_state(files[s_["preset_path"]].decode("utf-8-sig"), s_["cls"], f["params"])
            if new:
                files[s_["preset_path"]] = (new.encode("utf-8") if s_["cls"] == "Studio Verb"
                                            else b"\xef\xbb\xbf" + new.encode("utf-8"))
                done.append(s_["cls"])
    return done


def _play_reverb(block, files, f, label, report):
    """Reverb A / B / Blend: switch on the plug-in picked in the settings, bypass the channel's other reverbs, and
    set every Mixverb and Studio Verb on the channel for the song (Room Reverb stays as you set it), so you can also
    switch between them in Studio Pro. Returns the new block, or None when there's no reverb to work with."""
    want = f.get("play") or "As in the song"
    by_vibe = want == "Room Reverb (picked by vibe)"
    if by_vibe:
        want = "Room Reverb"
    slots = _inserts(block)
    if want == "As in the song":
        live = [s_ for s_ in slots if _is_reverb(s_, block) and not _is_bypassed(block, s_)]
        if not live:
            return None
        target = live[0]
    else:
        hit = [s_ for s_ in slots if s_["cls"] == want]
        if not hit:
            report["fx"].append(f"{label}: no {want} on this channel - add one to your template to use it "
                                f"(the channel was set as before)")
            return None
        target = hit[0]
        others = [s_ for s_ in slots if s_ is not target and _is_reverb(s_, block)]
        for s_ in sorted(others + [target], key=lambda x: -x["start"]):   # from the end: offsets stay valid
            block = _bypass(block, s_, s_ is not target)
    set_ = _set_all_reverbs(block, files, f)
    plays = target["cls"]
    if by_vibe and f.get("room") and target["preset_path"] in files:
        p_ = dict(f.get("params") or {}, room=f["room"])
        new = _fx_state(files[target["preset_path"]].decode("utf-8-sig"), "Room Reverb", p_)
        if new:
            files[target["preset_path"]] = b"\xef\xbb\xbf" + new.encode("utf-8")
            rm = f["room"]
            from .strategy import TYPE_NAME
            report["fx"].append(f"{label}: Room Reverb playing, room picked from {rm['why']}: {TYPE_NAME[rm['type']]}, "
                                f"{rm['size']:g} m, dampness {rm['damp'] * 100:.0f}% (your Length and Pre trims kept)"
                                + (f"; also set, bypassed, to compare: {', '.join(set_)}" if set_ else ""))
            return block
    how = "set for the song" if plays in set_ else "kept as you set it"
    extra = [c for c in set_ if c != plays]
    report["fx"].append(f"{label}: {plays} playing, {how} ({f['use']})"
                        + (f"; also set, bypassed, to compare: {', '.join(extra)}" if extra else ""))
    return block


def _apply_fx(xml, files, plan, report):
    """Set the four FX channels' effects and every track's sends to them."""
    fxdefs = {_fxkey(f["name"]): f for f in plan.get("fx_channels", [])}
    found = {}
    # from the end of the song backwards: switching a reverb on or off changes the text, and the channels
    # further down would otherwise move under us
    for start, end, label in reversed(_channels(xml, "AudioEffectChannel")):
        f = fxdefs.get(_fxkey(label))
        if not f:
            continue
        block = xml[start:end]
        uid = re.search(r'<UID x:id="uniqueID" uid="(\{[^}]*\})"', block).group(1)
        found[_fxkey(label)] = (uid, label)
        if f.get("params", {}).get("kind") in ("exciter", "grit", "double"):
            from .color import chain_state
            n_eq, done = 0, []
            for pos, s_ in enumerate(_inserts(block)):
                if s_["preset_path"] not in files:
                    continue
                res = chain_state(s_["cls"], files[s_["preset_path"]].decode("utf-8-sig"), f["params"], pos, n_eq)
                if s_["cls"] == "Pro EQ":
                    n_eq += 1
                if res:
                    txt, kind = res
                    files[s_["preset_path"]] = (txt.encode("utf-8") if kind == "json"
                                                else b"\xef\xbb\xbf" + txt.encode("utf-8"))
                    done.append(s_["cls"])
            report["fx"].append(f"{label}: " + (" > ".join(done) + f" set ({f['use']})" if done else
                                "no Pro EQ / Red Light Distortion / Chorus found - left as is"))
            continue
        if f.get("play"):
            nb = _play_reverb(block, files, f, label, report)
            if nb is not None:
                xml = xml[:start] + nb + xml[end:]
                continue
        slot = re.search(r'<Attributes x:id="deviceData" name="([^"]*)">.*?<String x:id="presetPath" text="([^"]*)"/>', block, re.S)
        cls = re.search(r'<Attributes x:id="classInfo"[^>]*\bname="([^"]*)"', block)
        if slot and cls and f.get("params") and slot.group(2) in files:
            new = _fx_state(files[slot.group(2)].decode("utf-8-sig"), cls.group(1), f["params"])
            if new:
                files[slot.group(2)] = b"\xef\xbb\xbf" + new.encode("utf-8")
                report["fx"].append(f"{label}: {cls.group(1)} set ({f['use']})")
            else:
                report["fx"].append(f"{label}: {cls.group(1)} left as is (Mix Prep writes Mixverb and Beat Delay settings)")
    for k, f in fxdefs.items():
        if k not in found and f.get("optional"):
            if f["name"] == "Blend":
                report["fx"].append("No FX channel named 'Blend': the short blend room was skipped (optional - "
                                    "add an FX channel named Blend with a Mixverb to use it)")
                continue
            if f["name"] != "Throw":
                continue
            if any(snd["fx"] == f["name"] for r in plan["tracks"] for snd in r.get("sends", [])):
                report["fx"].append(f"No FX channel named '{f['name']}': the vocal's delay throws ride its normal "
                                    f"delay send instead (add an FX channel named {f['name']} with a Beat Delay for "
                                    f"a dedicated echo)")
        elif k not in found:
            report["missing"].append(f"No FX channel named '{f['name']}' - its sends were skipped")
    # clear old sends to these FX channels, then add the plan's
    for uid, _ in found.values():
        xml = re.sub(r'\s*<Attributes name="Send\d+"[^>]*>\s*<Connection x:id="destination" objectID="'
                     + re.escape(uid) + r'/Input"[^>]*/>\s*<Attributes x:id="Panner".*?</Attributes>\s*</Attributes>',
                     "", xml, flags=re.S)
    n_sends = 0
    for r in plan["tracks"]:
        for snd in r.get("sends", []):
            hit = found.get(_fxkey(snd["fx"]))
            if not hit:
                continue
            uid, label = hit
            level = 10 ** (snd["level_db"] / 20.0)
            xml, ok = _add_send(xml, r["name"], lambda n, ind: _fx_send_block(uid, label, n, level, ind))
            n_sends += ok
    report["fx"].append(f"{n_sends} sends added to the FX channels")
    return xml


def _write_automation(xml, files, plan, report):
    """Volume-lane automation: fill each track's existing Volume envelope and set the channel to Read."""
    from . import envelope
    au = plan.get("automation") or {}
    lanes = au.get("lanes") or {}
    if not lanes:
        return xml
    if envelope.vol_value(0.0) is None:
        report["missing"].append("Volume automation is planned (see the report) but not written yet: "
                                 "the volume-lane scale isn't calibrated in this version")
        return xml
    sname = "Song/song.xml"
    if sname not in files:
        return xml
    sx = files[sname].decode("utf-8-sig")
    segs = envelope.tempo_map(sx)
    by_norm = {_norm(k): v for k, v in lanes.items()}
    written = 0
    for m in re.finditer(r"<MediaTrack\b[^>]*>(.*?)</MediaTrack>", sx, re.S):
        nm = re.search(r'\bname="([^"]*)"', m.group(0))
        ln = by_norm.get(_norm(nm.group(1))) if nm else None
        if not ln:
            continue
        reg = re.search(r'<AutomationRegion title="Volume" identity="param:///AudioMixer/(\{[^}]+\})/volume"'
                        r'.*?url="media:///([^"]+)"', m.group(1), re.S)
        if not reg:
            report["missing"].append(f"{nm.group(1)}: no Volume lane in the song - automation not written")
            continue
        uid, path = reg.group(1), reg.group(2).replace("%20", " ")
        pts = [(envelope.sec_to_beats(t, segs), envelope.vol_value(ln["fader_db"] + d)) for t, d in ln["points"]]
        files[path] = envelope.encode(pts)
        # channel to Read so the lane plays
        cm = re.search(r'(<UID x:id="uniqueID" uid="' + re.escape(uid) + r'"/>.*?)(<Attributes x:id="Inserts")', xml, re.S)
        if cm and '<Attributes x:id="Automation"' not in cm.group(1):
            xml = xml[:cm.start(2)] + '<Attributes x:id="Automation" mode="1"/>\r\n\t\t\t\t' + xml[cm.start(2):]
        elif cm:
            seg = re.sub(r'<Attributes x:id="Automation" mode="\d+"/>', '<Attributes x:id="Automation" mode="1"/>',
                         cm.group(1), count=1)
            xml = xml[:cm.start(1)] + seg + xml[cm.end(1):]
        written += 1
    if written:
        report["fx"].append(f"Volume automation written on {written} tracks (lanes set to Read)")
    return xml


def _write_send_automation(xml, files, plan, report):
    """Send-level lanes (section space, delay throws, tail swells): one AutomationRegion per send on the track,
    identity .../Sends/SendNN/sendlevel, points on the same scale as the volume lane (0 dB = 0.316)."""
    from . import envelope
    sa = plan.get("send_automation") or {}
    lanes = sa.get("lanes") or {}
    has_throw = any(_fxkey(lab) == _fxkey("Throw") for _, _, lab in _channels(xml, "AudioEffectChannel"))
    if has_throw and sa.get("throws"):
        # dedicated echo: the normal sends keep only the space/swell moves; the Throw send opens on the throws
        lanes = {k: dict(v) for k, v in (sa.get("lanes_base") or {}).items()}
        for name, th in sa["throws"].items():
            lanes.setdefault(name, {})["Throw"] = dict(send_db=th["on_db"], points=th["points"], absolute=True)
    sname = "Song/song.xml"
    if not lanes or sname not in files:
        return xml
    sbom = files[sname].startswith(b"\xef\xbb\xbf")
    sx = files[sname].decode("utf-8-sig")
    segs = envelope.tempo_map(sx)
    fx_uid = {}
    for start, end, label in _channels(xml, "AudioEffectChannel"):
        u = re.search(r'<UID x:id="uniqueID" uid="(\{[^}]*\})"', xml[start:end])
        if u:
            fx_uid[_fxkey(label)] = u.group(1)
    by_norm = {_norm(k): dict(v) for k, v in lanes.items()}
    # tracks with sends but no planned moves: any send lane already in the song is reset flat to the send level,
    # so old hand-drawn points can't override the level Mix Prep set
    end_s = max([ln["points"][-1][0] for by in lanes.values() for ln in by.values()] or [1.0])
    for r in plan.get("tracks", []):
        by = by_norm.setdefault(_norm(r["name"]), {})
        for snd in r.get("sends", []):
            if snd["fx"] not in by and not snd.get("throw"):
                by[snd["fx"]] = dict(send_db=snd["level_db"], points=[(0.0, 0.0), (max(end_s, 1.0), 0.0)],
                                     flat=True)
    written = 0
    out, pos = [], 0
    for m in re.finditer(r"<MediaTrack\b[^>]*>.*?</MediaTrack>", sx, re.S):
        tr = m.group(0)
        nm = re.search(r'\bname="([^"]*)"', tr)
        by_fx = by_norm.get(_norm(nm.group(1))) if nm else None
        cu = re.search(r'<UID x:id="channelID" uid="(\{[^}]*\})"', tr)
        if not by_fx or not cu:
            continue
        uid = cu.group(1)
        cm = re.search(r'<UID x:id="uniqueID" uid="' + re.escape(uid) + r'"/>.*?<Attributes x:id="Sends">(.*?)'
                       r'<Attributes x:id="Presets"', xml, re.S)
        if not cm:
            continue
        slots = dict((d, n) for n, d in re.findall(
            r'<Attributes name="(Send\d+)"[^>]*>\s*<Connection x:id="destination" objectID="(\{[^}]*\})/Input"',
            cm.group(1)))
        new_tr = tr
        for fx, ln in by_fx.items():
            fu = fx_uid.get(_fxkey(fx))
            if not fu and ln.get("flat"):
                continue        # an optional FX channel the song doesn't have (already reported): nothing to hold
            slot = slots.get(fu) if fu else None
            if not slot:
                report["missing"].append(f"{nm.group(1)}: no send to {fx} in the song - its send automation skipped")
                continue
            ident = f"param:///AudioMixer/{uid}/Sends/{slot}/sendlevel"
            reg = re.search(r'<AutomationRegion title="[^"]*" identity="' + re.escape(ident) + r'".*?url="media:///([^"]+)"',
                            new_tr, re.S)
            if reg:
                path = reg.group(1).replace("%20", " ")
            elif ln.get("flat"):
                continue            # nothing to reset, and no reason to add an empty lane
            else:
                path = f"Envelopes/{nm.group(1)}/MP Send {fx}.envelopex"
                region = (f'\t<AutomationRegion title="Send Level" identity="{ident}"\n'
                          f'\t\t\t\t\t                  metaIdentity="AudioSendSlot/sendlevel" userRenamed="0" '
                          f'color="FF42FFC8" mute="0">\n'
                          f'\t\t\t\t\t\t<Attributes x:id="attributes" paramVersion="1" height="80"/>\n'
                          f'\t\t\t\t\t\t<Url x:id="points" type="1" url="media:///{path}"/>\n'
                          f'\t\t\t\t\t</AutomationRegion>\n\t\t\t\t')
                lm = re.search(r'(<Attributes x:id="AutomationRegionList"[^>]*>.*?)(</Attributes>)', new_tr, re.S)
                if not lm:
                    report["missing"].append(f"{nm.group(1)}: no automation list on the track - send automation skipped")
                    continue
                new_tr = new_tr[:lm.start(2)] + region + new_tr[lm.start(2):]
            if ln.get("absolute"):      # throw send: silent, opened to send_db on the throws
                pts = [(envelope.sec_to_beats(t, segs), envelope.vol_value(ln["send_db"]) if d >= 0.5 else 0.0)
                       for t, d in ln["points"]]
            else:
                pts = [(envelope.sec_to_beats(t, segs), envelope.vol_value(ln["send_db"] + d)) for t, d in ln["points"]]
            files[path] = envelope.encode(pts)
            written += 0 if ln.get("flat") else 1
            # the track's automation mode covers its send lanes too
            ch = re.search(r'(<UID x:id="uniqueID" uid="' + re.escape(uid) + r'"/>.*?)(<Attributes x:id="Inserts")', xml, re.S)
            if ch and '<Attributes x:id="Automation"' not in ch.group(1):
                xml = xml[:ch.start(2)] + '<Attributes x:id="Automation" mode="1"/>\r\n\t\t\t\t' + xml[ch.start(2):]
        if new_tr != tr:
            out.append(sx[pos:m.start()] + new_tr)
            pos = m.end()
    if out:
        sx = "".join(out) + sx[pos:]
        files[sname] = (b"\xef\xbb\xbf" if sbom else b"") + sx.encode("utf-8")
    if written:
        report["fx"].append(f"Send automation written on {written} sends (lanes set to Read)")
    return xml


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
    report = dict(matched=[], unmatched_channels=[], unmatched_tracks=[], missing=[], sidechains=[], fx=[])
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
        if p and p.get("apply_flip") and abs(p.get("corr_best", 0)) >= 0.3:
            block = re.sub(r'(<Attributes x:id="InputFX"[^>]*?)invertPhaseL="\d"', r'\1invertPhaseL="1"', block, count=1)
            block = re.sub(r'(<Attributes x:id="InputFX"[^>]*?)invertPhaseR="\d"', r'\1invertPhaseR="1"', block, count=1)
        # inserts
        slots = _inserts(block)
        strips = [x for x in slots if x["name"] == vocalstrip.NAME or x["cls"] == vocalstrip.NAME]
        chain = plan.get("settings", {}).get("vocal_chain", vocalstrip.CHAINS[0])
        r_ins, bypass_stock = r, False
        is_vocal = "vocal" in (r.get("role") or "") + (r.get("bus") or "").lower()
        if strips and is_vocal and chain == "Stock plug-ins only":
            block = _bypass(block, strips[0], True)
            slots = _inserts(block)
            report["fx"].append(f"{label}: Vocal Strip bypassed - the stock plug-ins do the work")
        if strips and chain != "Stock plug-ins only" and is_vocal \
                and strips[0]["preset_path"] in files:
            active = chain == "Vocal Strip"
            vp, left, vnotes = vocalstrip.plan_params(r, active=active)
            try:
                edits_presets[strips[0]["preset_path"]] = vocalstrip.write(files[strips[0]["preset_path"]], vp)
            except (ValueError, KeyError, AttributeError, struct.error) as e:
                report["missing"].append(f"{label}: couldn't read its Vocal Strip state ({e}) - left as it was")
            else:
                block = _bypass(block, strips[0], not active)
                sb = _inserts(block)
                st_ = [x for x in sb if x["dev_uid"] == strips[0]["dev_uid"]][0]
                body = block[st_["start"]:st_["end"]]
                body = re.sub(r'<Attributes x:id="Presets" pname="[^"]*" dirty="\d"(?:/>|>\s*<Attributes x:id="url"[^>]*/>\s*</Attributes>)',
                              f'<Attributes x:id="Presets" pname="MP {r["name"]}" dirty="1"/>', body, count=1)
                block = block[:st_["start"]] + body + block[st_["end"]:]
                slots = _inserts(block)
                if active:
                    # the strip does the work: the Fat Channel and Compressor are set as usual but bypassed (switch
                    # back to compare); the Pro EQ keeps only what the strip can't do; no Exciter or Double sends
                    r["sends"] = [x for x in r.get("sends", []) if x["fx"] not in ("Exciter", "Double")]
                    r_ins = dict(r, proeq=left)
                    bypass_stock = True
                    report["fx"].append(f"{label}: Vocal Strip on - {vocalstrip.describe(vp)}; Fat Channel and "
                                        f"Compressor set the same and bypassed"
                                        + (f" ({'; '.join(vnotes)})" if vnotes else ""))
                else:
                    report["fx"].append(f"{label}: Vocal Strip set to the same starting point, bypassed - "
                                        f"{vocalstrip.describe(vp)}" + (f" ({'; '.join(vnotes)})" if vnotes else ""))
        jobs, missing = _plan_slots(r_ins, slots)
        if strips and is_vocal:
            # one chain on at a time: in Vocal Strip mode the Fat Channel and Compressor are set but bypassed and the
            # Pro EQ plays only if it has something left (keyed dips, extra bands); otherwise the stock chain is on
            for s_ in sorted([x for x in slots if x["cls"] in ("Fat Channel", "Compressor", "Pro EQ")],
                             key=lambda x: -x["start"]):
                if s_["cls"] == "Pro EQ":
                    off = bypass_stock and not r_ins.get("proeq")
                else:
                    off = bypass_stock
                block = _bypass(block, s_, off)
            slots = _inserts(block)
            jobs = [(next(x for x in slots if x["dev_uid"] == j[0]["dev_uid"]),) + tuple(j[1:]) for j in jobs]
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

    # mic-pair timing: Studio Pro keeps the Inspector "Delay" (seconds) on each track in Song/song.xml
    song_xml_name = "Song/song.xml"
    if song_xml_name in files:
        sx = files[song_xml_name].decode("utf-8-sig")
        sbom = files[song_xml_name].startswith(b"\xef\xbb\xbf")
        for p in plan.get("pairs", []):
            if abs(p.get("corr_best", 0)) < 0.3:
                continue
            want = {}
            if p.get("apply_delay"):
                early, ms = p["apply_delay"]
                want = {_norm(p["primary"]): 0.0, _norm(p["secondary"]): 0.0}
                want[_norm(early)] = ms / 1000.0
            for m in list(re.finditer(r"<MediaTrack\b[^>]*>", sx)):
                tag = m.group(0)
                nm = re.search(r'\bname="([^"]*)"', tag)
                if not nm or _norm(nm.group(1)) not in want:
                    continue
                sec = want[_norm(nm.group(1))]
                new = re.sub(r'\s+delay="[^"]*"', "", tag)
                if sec > 0:
                    new = re.sub(r'(\s+timeFormat=)', f' delay="{sec!r}"\\1', new, count=1) if "timeFormat=" in new \
                        else _set_attr(new, "delay", repr(sec))
                sx = sx.replace(tag, new, 1)
                if sec > 0:
                    report["fx"].append(f"{nm.group(1)}: track delay {sec * 1000:.2f} ms (mic pair with "
                                        f"{p['secondary'] if _norm(nm.group(1)) == _norm(p['primary']) else p['primary']})")
            if p.get("apply_flip"):
                report["fx"].append(f"{p['secondary']}: polarity inverted (mic pair)")
        files[song_xml_name] = (b"\xef\xbb\xbf" if sbom else b"") + sx.encode("utf-8")
    xml = _apply_fx(xml, files, plan, report)
    # Main bus: glue compressor if there is a Compressor insert; flag a reverb sitting on the whole mix
    ms = plan.get("master")
    mains = [c for c in _channels(xml, "AudioOutputChannel") if c[2].strip().lower() == "main"]
    if ms and mains:
        start, end, label = mains[0]
        block = xml[start:end]
        slots = _inserts(block)
        comps = [s_ for s_ in slots if s_["cls"] == "Compressor"]
        if not ms.get("comp"):
            report["fx"].append("Main: Compressor left as you have it (turned off in Mix Prep)")
        elif comps:
            s_ = comps[0]
            files[s_["preset_path"]] = json.dumps(compressor.build_data(ms["comp"]), indent="\t").encode("utf-8")
            body = block[s_["start"]:s_["end"]]
            body = re.sub(r'<Attributes x:id="Presets" pname="[^"]*" dirty="\d"(?:/>|>\s*<Attributes x:id="url"[^>]*/>\s*</Attributes>)',
                          '<Attributes x:id="Presets" pname="MP Main glue" dirty="1"/>', body, count=1)
            block = block[:s_["start"]] + body + block[s_["end"]:]
            xml = xml[:start] + block + xml[end:]
            end = start + len(block)
            slots = _inserts(block)          # offsets moved with the edit
            report["fx"].append("Main: glue Compressor set" if ms["comp"]["ratio"] > 1 else
                                "Main: Compressor at 1:1 (gain stage only, no compression)")
        elif not any(s_["cls"] == "Multiband Dynamics" for s_ in slots):
            report["missing"].append("Main has no Compressor insert - add one and rerun to get the glue compressor set")
        mbs = [s_ for s_ in slots if s_["cls"] == "Multiband Dynamics"]
        mbp = ms.get("multiband")
        if mbs and not mbp:
            report["fx"].append("Main: Multiband Dynamics left as you have it (Main multiband Off in Mix Prep)")
        elif mbs and mbs[0]["preset_path"] in files:
            from . import multiband
            s_ = mbs[0]
            old = files[s_["preset_path"]].decode("utf-8-sig")
            files[s_["preset_path"]] = b"\xef\xbb\xbf" + _set_xml_attrs(old, multiband.preset_attrs(mbp)).encode("utf-8")
            block = xml[start:end]
            block = _bypass(block, s_, False)
            slots = _inserts(block)
            s_ = [x for x in slots if x["cls"] == "Multiband Dynamics"][0]
            body = block[s_["start"]:s_["end"]]
            body = re.sub(r'<Attributes x:id="Presets" pname="[^"]*" dirty="\d"(?:/>|>\s*<Attributes x:id="url"[^>]*/>\s*</Attributes>)',
                          '<Attributes x:id="Presets" pname="MP Main multiband" dirty="1"/>', body, count=1)
            block = block[:s_["start"]] + body + block[s_["end"]:]
            xml = xml[:start] + block + xml[end:]
            end = start + len(block)
            slots = _inserts(block)
            report["fx"].append(f"Main: Multiband Dynamics set ({mbp['strength']}, about {mbp['gr']:g} dB on each "
                                f"band's loud moments) and switched on")
        elif mbp:
            report["missing"].append("Main has no Multiband Dynamics: add one after the Pro EQ (before the Limiter) "
                                     "and rerun to get the band-by-band smoothing")
        mb = plan.get("mix_balance") or {}
        meq = mb.get("main_eq") or []
        eqs = [s_ for s_ in slots if s_["cls"] == "Pro EQ"]
        if not plan.get("settings", {}).get("main_eq", True):
            report["fx"].append("Main: Pro EQ left as you have it (Main tone EQ turned off in Mix Prep)")
        elif eqs:
            s_ = eqs[0]
            # whole-mix tone, plus a gentle 40 Hz low cut (12 dB/oct) that only trims sub-bass rumble nobody hears
            files[s_["preset_path"]] = json.dumps(proeq.build_data(dict(bands=meq, lowcut=MAIN_LOWCUT)),
                                                  indent="\t").encode("utf-8")
            block = xml[start:end]
            body = block[s_["start"]:s_["end"]]
            body = re.sub(r'<Attributes x:id="Presets" pname="[^"]*" dirty="\d"(?:/>|>\s*<Attributes x:id="url"[^>]*/>\s*</Attributes>)',
                          '<Attributes x:id="Presets" pname="MP Main Tone" dirty="1"/>', body, count=1)
            block = block[:s_["start"]] + body + block[s_["end"]:]
            xml = xml[:start] + block + xml[end:]
            end = start + len(block)
            report["fx"].append(("Main: Pro EQ set (gentle whole-mix tone" if meq else
                                 "Main: Pro EQ set (no whole-mix tone needed") +
                                f"; low cut {MAIN_LOWCUT:.0f} Hz, 12 dB/oct, to trim inaudible rumble)")
        elif meq:
            report["missing"].append("Main has no Pro EQ: add one between the Compressor and the Limiter and rerun, "
                                     "or load the 'MP Main Tone' preset from the Pro EQ Presets folder")
        bps = [s_ for s_ in slots if s_["cls"] == "Binaural Pan"]
        if bps and bps[0]["preset_path"] in files:
            # neutral until an export is measured: 'Fine-tune master from an export' sets the width from there
            old = files[bps[0]["preset_path"]].decode("utf-8-sig")
            files[bps[0]["preset_path"]] = b"\xef\xbb\xbf" + _set_xml_attrs(
                old, dict(stereowidth="100", monomode="0", pan="0.5")).encode("utf-8")
            report["fx"].append("Main: Binaural Pan width 100% - 'Fine-tune master from an export' sets the stereo "
                                "width from your export")
        lims = [s_ for s_ in slots if s_["cls"] == "Limiter"]
        if lims and lims[0]["preset_path"] in files:
            old = files[lims[0]["preset_path"]].decode("utf-8-sig")
            mst = ms.get("master")
            # the limiter only catches peaks: threshold -1 (a lower threshold drives the whole mix into it and
            # squashes it - Running to You breathed again going from -9 to -1); with Master on the glue's makeup
            # does the pushing
            pre = bool(mst and mst.get("premaster"))
            vals = (dict(ceiling="0", highqual="1", thresholdrel="0") if pre else
                    dict(ceiling="-1", highqual="1", thresholdrel="0" if mst else "-1"))
            new = _set_xml_attrs(old, vals)
            files[lims[0]["preset_path"]] = b"\xef\xbb\xbf" + new.encode("utf-8")
            if pre:
                report["fx"].append("Main: pre-master - Limiter at 0 dB (inert at these levels): bypass it before "
                                    "you export for mastering")
            elif mst:
                report["fx"].append(f"Main: master for {mst['target']:.0f} LUFS - Compressor makeup +{mst['makeup']:.1f} dB "
                                    f"into the Limiter (ceiling -1 dB, True Peak on, threshold 0). Keep the limiter on "
                                    f"when you export")
            else:
                report["fx"].append("Main: Limiter ceiling -1 dB, threshold -1 dB (catches peaks only, no squash), "
                                    "True Peak on")
        elif ms.get("master"):
            report["missing"].append("Main has no Limiter: add one after the Pro EQ and rerun - the master setting "
                                     "pushes the Compressor's makeup into it")
        mst_ = ms.get("master") or {}
        if mst_.get("premaster"):
            start, end, _l = [c for c in _channels(xml, "AudioOutputChannel") if c[2].strip().lower() == "main"][0]
            he = xml.find(">", start) + 1
            xml = xml[:start] + _set_attr(xml[start:he], "gain", repr(10 ** (mst_["main_gain"] / 20.0))) + xml[he:]
            report["fx"].append(f"Main: fader {mst_['main_gain']:+.1f} dB for the pre-master level (about -20 LUFS, "
                                f"peaks near -6 dBTP - fine-tune from an export)")
        if any(s_["cls"] in ("Mixverb", "Room Reverb", "Open Air") for s_ in slots):
            report["missing"].append("Main has a reverb insert: with ReverbA/B as sends it puts reverb on the kick "
                                     "and bass too - consider removing it")
    report["unmatched_tracks"] = [r["name"] for r in plan["tracks"] if _norm(r["name"]) not in seen]
    xml = _write_automation(xml, files, plan, report)
    xml = _write_send_automation(xml, files, plan, report)
    # VCA groups (and tracks you didn't use, muted)
    from . import vca as _vca
    cname = "Devices/mixerconsole.xml"
    cbom = files.get(cname, b"").startswith(b"\xef\xbb\xbf")
    console = files[cname].decode("utf-8-sig") if cname in files else None
    xml, console, vnotes = _vca.apply(xml, console, plan, plan.get("vca_mode", "By family"),
                                      _channels, _norm, _set_attr)
    if console is not None:
        files[cname] = (b"\xef\xbb\xbf" if cbom else b"") + console.encode("utf-8")
    report["fx"] += vnotes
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
