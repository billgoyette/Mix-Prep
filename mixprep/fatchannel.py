"""Write Fat Channel presets (.preset) for Fender Studio Pro.

A .preset is a zip with two files:
  metainfo.xml    - labels (UTF-8 with BOM, CRLF line endings)
  data.dsppreset  - JSON with the plug-in's settings in real units
Templates are copied from a preset saved by Studio Pro 8.2.1.

Units in data.dsppreset: hpf in Hz; thresholds, gains and ranges in dB;
attack/release in seconds; ratio as N (for N:1); on/off as 0.0/1.0.
"""
import copy
import json
import os
import time
import zipfile
from xml.sax.saxutils import quoteattr

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "fatchannel_data_template.json"), encoding="utf-8") as fh:
    DATA_TEMPLATE = json.load(fh)
with open(os.path.join(HERE, "fatchannel_meta_template.xml"), "rb") as fh:
    META_TEMPLATE = fh.read().decode("utf-8-sig")


def _set_attr(xml, attr_id, value):
    start = xml.index(f'id="{attr_id}"')
    vstart = xml.index('value="', start) + len('value="')
    vend = xml.index('"', vstart)
    return xml[:vstart] + quoteattr(value)[1:-1] + xml[vend:]


def build_data(s):
    """s: dict of settings (see keys below); anything missing stays at default/off."""
    d = copy.deepcopy(DATA_TEMPLATE)
    p = d["parameters"]
    if s.get("hpf"):
        p["filter"]["hpf"] = float(s["hpf"])
    g = s.get("gate")
    if g:
        p["gate"].update(on=1.0, expander=1.0 if g.get("expander") else 0.0,
                         threshold=float(g["threshold"]), range=float(g.get("range", -12)),
                         attack=float(g.get("attack", 0.002)), release=float(g.get("release", 0.15)))
    c = s.get("comp")
    if c:
        p["comp"].update(on=1.0, threshold=float(c["threshold"]), ratio=float(c["ratio"]),
                         attack=float(c["attack"]), release=float(c["release"]),
                         gain=float(c.get("gain", 0.0)), softknee=1.0 if c.get("softknee", True) else 0.0)
    bands = s.get("eq") or []
    if bands:
        p["eq"]["eqallon"] = 1.0
        for b in bands:
            n = int(b["band"])
            p["eq"][f"eqbandon{n}"] = 1.0
            p["eq"][f"eqgain{n}"] = float(b["gain"])
            p["eq"][f"eqfreq{n}"] = float(b["freq"])
            p["eq"][f"eqq{n}"] = float(b.get("q", 0.6))
            if n in (1, 4) and "shelf" in b:
                p["eq"][f"eqbandop{n}"] = 1.0 if b["shelf"] else 0.0
    lim = s.get("limit")
    if lim:
        p["limit"].update(limiteron=1.0, threshold=float(lim.get("threshold", -1.0)))
    if s.get("eq_before_comp"):
        p["opt"]["swapcompeq"] = 1.0
    return d


def write_zip_preset(path, meta_template, data_obj, title, description):
    data = json.dumps(data_obj, indent="\t")
    meta = _set_attr(meta_template, "Document:Title", title)
    if 'id="Document:Description"' in meta:
        meta = _set_attr(meta, "Document:Description", description)
    else:
        meta = meta.replace('\t<Attribute id="Document:Title"',
                            f'\t<Attribute id="Document:Description" value={quoteattr(description)}/>\r\n\t<Attribute id="Document:Title"', 1)
    meta = _set_attr(meta, "Document:Creator", "Mix Prep")
    stamp = time.localtime()[:6]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("data.dsppreset", stamp), data.encode("utf-8"), zipfile.ZIP_DEFLATED)
        z.writestr(zipfile.ZipInfo("metainfo.xml", stamp), ("\ufeff" + meta).encode("utf-8"), zipfile.ZIP_DEFLATED)
    return path


def write_preset(path, title, settings, description="Mix Prep starting point"):
    """Fat Channel XT preset."""
    return write_zip_preset(path, META_TEMPLATE, build_data(settings), title, description)
