"""VCA groups in the (Mix Prep) song, and unused tracks muted.

How Studio Pro stores a VCA (Devices/audiomixer.xml):
  <ChannelGroup name="AudioVCA">  <AudioVCAChannel gain=".." name="ChannelNN" label="Vocal" ..> <UID uid="{..}"/>
  and on each assigned track channel, after its InputFX attributes:
  <Attributes x:id="VCATarget" diffToMaster="<the track's own fader, dB>">
      <Connection x:id="vcaTarget" objectID="{VCA uid}/Output" friendlyName="Vocal"/></Attributes>
  The track's gain attribute is the combined level: its own fader (diffToMaster) plus the VCA's.
Devices/mixerconsole.xml lists channels for the console's show/hide; a new VCA is added there too.

Mix Prep's fader is the level the track should have, so for a track on a VCA it writes diffToMaster = fader - VCA.
With "VCA groups: By family", the families get VCAs at 0 dB (a matching VCA already in the template is reused).
"""
import math
import re
import uuid
from . import roles as _roles
from xml.sax.saxutils import escape as _esc, unescape as _unesc


def _attr(v):
    return _esc(v, {'"': "&quot;"})

# family, roles, names a VCA in the template may already have
FAMILIES = [
    ("Drums", ("kick", "snare", "toms", "hats", "overheads", "room", "drums", "loop"), ("drums", "drum", "kit")),
    ("Percussion", ("percussion", "shaker", "tambourine", "claps", "perc_loop"),
     ("percussion", "perc", "shakers", "tambourines")),
    ("Bass", ("bass",), ("bass",)),
    # mandolin sits with the acoustics (same strummed/picked bed); banjo and the slide instruments (resonator,
    # steel) are the featured twang; orchestral strings ride apart from the keys and pads
    ("Acoustics", ("acoustic", "mandolin"), ("acoustics", "acoustic", "ags", "guitars", "guitar", "gtrs")),
    ("Electrics", ("electric", "lead_guitar"), ("electrics", "electric", "egs", "guitars", "guitar", "gtrs")),
    ("Banjo & Reso", ("banjo", "dobro", "steel"), ("banjo & reso", "strings & steel", "banjo", "reso", "dobro", "steel", "twang")),
    ("Harmonica", ("harmonica",), ("harmonica", "harp")),
    ("Strings", ("strings", "fiddle"), ("strings", "string", "orchestra", "orch", "fiddles", "fiddle")),
    ("Keys & Pads", ("piano", "organ", "pad", "choir", "synth", "keys"),
     ("keys & pads", "keys", "keyboards", "pads", "synths")),
    ("Vocals", ("lead_vocal", "bgv"), ("vocals", "vocal", "vox", "voices", "bgvs")),
]
# family VCAs earlier versions made: reused under the new name, and their tracks regrouped
RETIRED = {"strings & steel"}
_FAM_ROLES = {ro for _f, rs, _a in FAMILIES for ro in rs}
VCA_MODES = ["By family", "Keep mine", "Off"]


def _db(g):
    return 20 * math.log10(max(float(g), 1e-9))


def _vcas(xml):
    out = []
    for m in re.finditer(r'<AudioVCAChannel\b[^>]*>.*?</AudioVCAChannel>', xml, re.S):
        head = m.group(0)
        lab = re.search(r'\blabel="([^"]*)"', head)
        g = re.search(r'\bgain="([^"]*)"', head)
        u = re.search(r'uid="(\{[^}]+\})"', head)
        if lab and u:
            out.append(dict(start=m.start(), end=m.end(), label=_unesc(lab.group(1), {"&quot;": '"'}), uid=u.group(1),
                            gain_db=_db(g.group(1)) if g else 0.0))
    return out


_CUR = re.compile(r'<Attributes x:id="VCATarget"[^>]*>\s*<Connection x:id="vcaTarget" objectID="(\{[^}]+\})/Output"'
                  r'[^>]*/>\s*</Attributes>')


def _base(role, label):
    """The family role for a track; a left-out track has no analysis, so it goes by its name."""
    role = role or _roles.guess_role(label)
    if role in _FAM_ROLES:
        return role
    b = _roles.base_role(role) if role else None
    return b


FAMILY_NAMES = [f for f, _r, _a in FAMILIES]
NO_VCA = "None"


def family_for(role, name=""):
    """Mix Prep's best guess of the VCA family for a track (None when it has no family)."""
    fam_of_role = {ro: fam for fam, rs, _a in FAMILIES for ro in rs}
    return fam_of_role.get(_base(role, name))


def _pick(r, label):
    """(family or None, chosen in the track list?)"""
    ch = (r or {}).get("vca")
    if ch == NO_VCA:
        return None, True
    if ch in FAMILY_NAMES:
        return ch, True
    return family_for((r or {}).get("role"), label), False


def _connect(block, target, level_db):
    """Put the channel on a VCA, its own fader set so its level stays level_db."""
    diff = level_db - target["gain_db"]
    new = (f'<Attributes x:id="VCATarget" diffToMaster="{diff!r}">\n'
           f'\t\t\t\t\t<Connection x:id="vcaTarget" objectID="{target["uid"]}/Output" '
           f'friendlyName="{_attr(target["label"])}"/>\n\t\t\t\t</Attributes>')
    cur = _CUR.search(block)
    if cur:
        return block[:cur.start()] + new + block[cur.end():]
    ifx = re.search(r'<Attributes x:id="InputFX"[^>]*/>', block)
    if ifx:
        return block[:ifx.end()] + "\n\t\t\t\t" + new + block[ifx.end():]
    return block


def apply(xml, console, plan, mode, channels_fn, norm, set_attr):
    """Returns (audiomixer xml, mixerconsole xml or None, report lines)."""
    notes = []
    by_norm = {norm(r["name"]): r for r in plan["tracks"]}
    vcas = _vcas(xml)
    vca_by_uid = {v["uid"]: v for v in vcas}
    new_vcas = []
    managed = {}                                   # family -> vca uid
    if mode == "By family":
        fams = {}
        for r in plan["tracks"]:
            if not r.get("skip"):
                f_, _set = _pick(r, r["name"])
                if f_:
                    fams.setdefault(f_, []).append(r["name"])
        # every family in the song gets a VCA, even with one track, so the whole mix can be moved by VCAs
        for fam, fam_roles, aliases in FAMILIES:
            members = fams.get(fam)
            if not members:
                continue
            hit = next((v for v in vcas + new_vcas if v["label"].strip().lower() in aliases), None)
            if hit is None:
                hit = dict(label=fam, uid="{" + str(uuid.uuid4()).upper() + "}", gain_db=0.0, new=True)
                new_vcas.append(hit)
                vca_by_uid[hit["uid"]] = hit
            elif hit["label"].strip().lower() in RETIRED:
                notes.append(f"VCA {hit['label']}: renamed {fam} (Mix Prep's families changed)")
                hit["label"] = fam
                hit["rename"] = True
            managed[fam] = hit["uid"]
        # managed VCAs start at 0 dB: the mix sounds as Mix Prep made it until you move one
        for v in vcas:
            if v["uid"] in managed.values() and abs(v["gain_db"]) > 0.05:
                notes.append(f"VCA {v['label']}: reset from {v['gain_db']:+.1f} dB to 0 dB")
                v["gain_db"] = 0.0
    fam_of_role = {ro: fam for fam, rs, _a in FAMILIES for ro in rs}

    # track channels: assignments, diffToMaster, mutes for unused tracks
    # mute only tracks you left out on purpose (unticked, or muted in the song) - a channel whose name didn't match
    # any audio file stays as it is, so a naming slip can't silently drop a part
    left_out = {norm(x["file"]) for x in plan.get("skipped", [])
                if x.get("reason") in ("unticked in the track list", "muted in the song")}
    out, pos, assigned, muted = [], 0, {}, []
    for start, end, label in channels_fn(xml):
        out.append(xml[pos:start])
        block = xml[start:end]
        pos = end
        r = by_norm.get(norm(label))
        head_end = block.find(">") + 1
        head = block[:head_end]
        if r is None or r.get("skip"):
            gone = r is not None or norm(label) in left_out
            if gone and 'mute="1"' not in head:
                head = set_attr(head, "mute", "1")
                muted.append(label)
            block = head + block[head_end:]
            if gone and mode == "By family":     # a muted part still joins its family, so unmuting it later fits
                fam = _pick(r, label)[0]
                g = re.search(r'\bgain="([^"]*)"', head)
                if fam in managed and g:
                    block = _connect(block, vca_by_uid[managed[fam]], _db(g.group(1)))
                    assigned.setdefault(vca_by_uid[managed[fam]]["label"], []).append(label)
            out.append(block)
            continue
        cur = re.search(r'<Attributes x:id="VCATarget"[^>]*>\s*<Connection x:id="vcaTarget" objectID="(\{[^}]+\})/Output"'
                        r'[^>]*/>\s*</Attributes>', block)
        target = vca_by_uid.get(cur.group(1)) if cur else None
        fam, chosen = _pick(r, label)
        if mode == "By family" and chosen and fam is None:
            # set to no VCA in the track list: off a Mix Prep VCA (one of your own you can keep)
            if target is not None and (target["uid"] in managed.values()
                                       or target["label"].strip().lower() in RETIRED
                                       or target["label"] in FAMILY_NAMES):
                block = _CUR.sub("", block, count=1)
                target = None
        elif mode == "By family" and fam in managed:
            mine_unmanaged = target is not None and target["uid"] not in managed.values() \
                and target["label"].strip().lower() not in RETIRED
            if chosen or not mine_unmanaged:       # a track you put on your own VCA stays there, unless you chose
                target = vca_by_uid[managed[fam]]
        if target is not None and mode != "Off":
            block = _connect(block, target, r["fader_db"])
            assigned.setdefault(target["label"], []).append(label)
        out.append(block)
    out.append(xml[pos:])
    xml = "".join(out)

    # VCA channels: levels, then the new ones
    for v in sorted(_vcas(xml), key=lambda v: -v["start"]):
        mv = vca_by_uid.get(v["uid"])
        if mv is not None:
            seg = xml[v["start"]:v["end"]]
            he = seg.find(">") + 1
            hd = set_attr(seg[:he], "gain", repr(10 ** (mv["gain_db"] / 20)))
            if mv.get("rename"):
                hd = set_attr(hd, "label", _attr(mv["label"]))
            seg = hd + seg[he:]
            xml = xml[:v["start"]] + seg + xml[v["end"]:]
    if new_vcas:
        color = re.search(r'<AudioEffectChannel\b[^>]*\bcolor="([^"]*)"', xml)
        color = color.group(1) if color else "\ufff900000000"
        grp = re.search(r'<ChannelGroup name="AudioVCA"[^>]*>', xml)
        if not grp:
            eff_end = xml.rfind("</ChannelGroup>", 0, xml.find('<Attributes x:id="ListenBusManager"'))
            ins = eff_end + len("</ChannelGroup>")
            xml = xml[:ins] + '\n\t\t<ChannelGroup name="AudioVCA" flags="1">\n\t\t</ChannelGroup>' + xml[ins:]
            grp = re.search(r'<ChannelGroup name="AudioVCA"[^>]*>', xml)
        gend = xml.find("</ChannelGroup>", grp.end())
        gend = xml.rfind("\n", 0, gend) + 1                # insert before the closing tag's line
        used = [int(n) for n in re.findall(r'<AudioVCAChannel\b[^>]*\bname="Channel(\d+)"', xml)]
        nxt = max(used + [0]) + 1
        add = ""
        for v in new_vcas:
            add += (f'\t\t\t<AudioVCAChannel gain="1" iconid="" name="Channel{nxt:02d}" label="{_attr(v["label"])}" '
                    f'mute="0" solo="2" soloSafe="0" color="{color}">\n'
                    f'\t\t\t\t<UID x:id="uniqueID" uid="{v["uid"]}"/>\n\t\t\t</AudioVCAChannel>\n')
            nxt += 1
        xml = xml[:gend] + add + xml[gend:]
        if console is not None:
            sec_end = console.find("</Section>")
            orders = [int(o) for o in re.findall(r'order="(\d+)"', console)] or [0]
            o = max(orders) + 1
            sections = ""
            for v in new_vcas:
                sections += (f'\t\t<Section path="{v["uid"].strip("{}").replace("-", "")}">\n'
                             f'\t\t\t<Attributes visible="1" expanded="0" order="{o}"/>\n\t\t</Section>\n')
                o += 1
            last = console.rfind("</Section>")
            if last > 0:
                cut = last + len("</Section>")
                console = console[:cut] + "\n" + sections.rstrip("\n") + console[cut:]
            uids = "".join(f'\t\t\t\t<UID uid="{v["uid"]}"/>\n' for v in new_vcas)
            console = re.sub(r'(<List x:id="visible">.*?)(\s*</List>)',
                             lambda m: m.group(1) + "\n" + uids.rstrip("\n") + m.group(2), console, flags=re.S)
    for lab, tr in assigned.items():
        notes.append(f"VCA {lab}: " + ", ".join(tr))
    if new_vcas:
        notes.insert(0, "New VCAs at 0 dB: " + ", ".join(v["label"] for v in new_vcas))
    if muted:
        notes.append("Muted (not used in this mix): " + ", ".join(muted))
    return xml, console, notes
