"""Write presets for Studio Pro's Pro EQ3.

Bands: lf, lmf, mf, hmf, hf (+ lowcut, highcut). Per band: gain dB, freq Hz, q,
active, dynamic (0/1), dynthreshold dB, dynrange dB. lftype/hftype 0 = Peaking,
1 = Shelf 6dB. lcslope/hcslope 1 = 12 dB/oct. When the plug-in's Sidechain is
set to another track, its dynamic bands follow that track (set in the song, not
the preset).
"""
import copy
import json
import math
import os

from .fatchannel import write_zip_preset

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "proeq_data_template.json"), encoding="utf-8") as fh:
    DATA_TEMPLATE = json.load(fh)
with open(os.path.join(HERE, "proeq_meta_template.xml"), "rb") as fh:
    META_TEMPLATE = fh.read().decode("utf-8-sig")

SECTIONS = {"lf": "lowfrequency", "lmf": "lowmidfrequency", "mf": "midfrequency",
            "hmf": "highmidfrequency", "hf": "highfrequency"}
CENTERS = {"lf": 100, "lmf": 400, "mf": 1500, "hmf": 4500, "hf": 10000}


def assign_bands(moves):
    """Give each move (dict with freq) a band name, nearest free band in log frequency."""
    free = list(SECTIONS)
    out = []
    for m in moves:
        if not free:
            break
        free.sort(key=lambda b: abs(math.log(m["freq"] / CENTERS[b])))
        b = free.pop(0)
        out.append(dict(m, band=b))
    return out


def build_data(s):
    d = copy.deepcopy(DATA_TEMPLATE)
    p = d["parameters"]
    p["linearlowcut"]["linearphaseactive"] = 0.0
    p["lowcut"].update(lcactive=1.0 if s.get("lowcut") else 0.0, lcfreq=float(s.get("lowcut") or 75.0),
                       lcslope=float(s.get("lcslope", 1.0)))
    p["highcut"].update(hcactive=0.0, hcfreq=20000.0)
    for b, sec in SECTIONS.items():
        q = p[sec]
        q.update({f"{b}gain": 0.0, f"{b}active": 0.0, f"{b}solo": 0.0, f"{b}dynamic": 0.0,
                  f"{b}dynthreshold": 0.0, f"{b}dynrange": 0.0})
        if f"{b}type" in q:
            q[f"{b}type"] = 0.0
    for m in s.get("bands", []):
        b, q = m["band"], p[SECTIONS[m["band"]]]
        q[f"{b}active"] = 1.0
        q[f"{b}freq"] = float(m["freq"])
        q[f"{b}q"] = float(m.get("q", 1.0))
        q[f"{b}gain"] = float(m.get("gain", 0.0))
        if f"{b}type" in q:
            q[f"{b}type"] = 1.0 if m.get("shelf") else 0.0
        if m.get("dynamic"):
            q[f"{b}dynamic"] = 1.0
            q[f"{b}dynthreshold"] = float(m["threshold"])
            q[f"{b}dynrange"] = float(m["range"])
    p["gain"].update(gain=0.0, autogain=0.0, highqual=1.0)
    p["opt"]["showDynamics"] = 1.0
    return d


def write_preset(path, title, settings, description="Mix Prep starting point"):
    return write_zip_preset(path, META_TEMPLATE, build_data(settings), title, description)
