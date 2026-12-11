"""Write presets for Studio Pro's stock Compressor (Fender, 'studiocomp').

Units: threshold/gain/ingain dB; attack/release in MILLISECONDS; ratio N (N:1);
knee dB; mix 0..1; switches 0.0/1.0. internalsidechain = sidechain Filter on;
sidechainfreqlow/high = filter Low Cut / High Cut in Hz. The external sidechain
source is not stored in a preset - pick it with the plug-in's Sidechain button.
"""
import copy
import json
import os

from .fatchannel import write_zip_preset

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "compressor_data_template.json"), encoding="utf-8") as fh:
    DATA_TEMPLATE = json.load(fh)
with open(os.path.join(HERE, "compressor_meta_template.xml"), "rb") as fh:
    META_TEMPLATE = fh.read().decode("utf-8-sig")


def build_data(c):
    d = copy.deepcopy(DATA_TEMPLATE)
    p = d["parameters"]["studiocomp"]
    p.update(
        threshold=float(c["threshold"]), ratio=float(c["ratio"]), knee=float(c.get("knee", 6.0)),
        attack=float(c["attack_ms"]), release=float(c["release_ms"]),
        gain=float(c.get("makeup", 0.0)), ingain=0.0, autogain=0.0,
        autospeed=1.0 if c.get("auto_release") else 0.0, dualband=0.0,
        internalsidechain=1.0 if c.get("sc_filter") else 0.0,
        sidechainfreqlow=float(c.get("sc_low", 20.0)), sidechainfreqhigh=float(c.get("sc_high", 20000.0)),
        sidechainlisten=0.0, swapfreqs=0.0, linked=1.0,
        lookahead=1.0 if c.get("lookahead") else 0.0, mix=float(c.get("mix", 1.0)),
    )
    return d


def write_preset(path, title, settings, description="Mix Prep starting point"):
    return write_zip_preset(path, META_TEMPLATE, build_data(settings), title, description)
