"""Color: parallel harmonic FX buses built from stock plugins - a vocal exciter, a bass grit bus and a doubler.

Exciter    Pro EQ (steep low cut ~3.5 kHz) -> Red Light Distortion (light) -> Pro EQ (high cut ~12 kHz).
           Only the top of the sound is distorted, then mixed in low: air and presence without EQ harshness.
           Lead vocal, backing vocals, acoustic guitars, mandolin, banjo, dobro.
Bass Grit  Pro EQ (low cut ~700 Hz) -> Red Light Distortion (more drive) -> Pro EQ (high cut ~5 kHz).
           The low end stays clean; the upper harmonics make the line audible on small speakers.
Double     Chorus in Doubler mode, 1 voice, ~18 ms, slow small LFO, wide, low cut 200 Hz, 100% wet.
           The lead vocal (choruses lift it with send automation) and backing vocals.

Each bus is optional: used only when the song has an FX channel with that name. How much each part is sent
depends on the tonal target / era vibe, then on the Color setting.
"""
COLOR = ["Off", "Subtle", "Normal", "More", "Heavy"]
COLOR_OFFSET = {"Subtle": -4.0, "Normal": 0.0, "More": 3.0, "Heavy": 6.0}
COLOR_WHEN = ["All the time", "Choruses and bridge", "Follow the energy"]
COLOR_FX = ("Exciter", "Bass Grit", "Double")
TRACK_COLOR = ["Auto", "None", "Exciter", "Double", "Exciter + Double", "Grit"]
# send levels (at Normal) when you pick a bus for a part by hand and its style has none for it
FORCED = {"Exciter": {"lead_vocal": -18, "bgv": -20, "choir": -22, "_": -22},
          "Double": {"lead_vocal": -16, "bgv": -12, "choir": -14, "_": -14},
          "Bass Grit": {"bass": -14, "_": -18}}
BACK_DB = -12.0
# by-ear calibration (Running to You): the buses' sends wanted this much more than the tables above
TRIM = {"Exciter": 20.0, "Double": 15.0, "Bass Grit": 0.0}
SEND_TOP = 0.0          # no color send above 0 dB, reached only at the top Color step (Heavy)
_TOP_STEP = max(COLOR_OFFSET.values())


def _shift(row, fx):
    """How far a bus's sends move down so the part sent hardest in this style reaches 0 dB at Heavy (-6 at
    Normal). The other parts keep their distance below it."""
    lead_x, bgv_x, ac_x, grit, lead_d, bgv_d = row
    cols = {"Exciter": [lead_x, bgv_x, ac_x], "Double": [lead_d, bgv_d], "Bass Grit": [grit]}[fx]
    cols = [c for c in cols if c is not None] or [max(FORCED[fx].values())]
    return min(0.0, SEND_TOP - _TOP_STEP - (max(cols) + TRIM[fx]))


def _level(lv, fx, row, o):
    return round(min(lv + TRIM[fx] + _shift(row, fx), SEND_TOP - _TOP_STEP) + o)     # "Choruses and bridge": how far the color sits back in the other sections

# send dB at "Normal" for each tonal target: (lead exciter, bgv exciter, acoustic exciter, bass grit, lead double,
# bgv double). None = no send. Lead double: "always" style (60s ADT) gets 'A' suffix handled below.
_T = {
    "Modern Nashville": (-18, -22, -22, -14, None, -14),
    "Modern Pop": (-16, -20, -22, -13, -16, -12),
    "Natural / Americana": (None, None, -26, -18, None, -16),
    "Classic (70s/80s)": (-21, None, -24, -16, None, -14),
    "Worship": (-19, -22, -22, -15, -18, -12),
    "Indie Pop": (-18, -22, -20, -14, -15, -12),
    "Folk": (None, None, None, -21, None, None),
    "Modern Alt Folk": (-23, None, -22, -16, -18, -14),
    "50s (mono, tape, echo chamber)": (None, None, None, -19, None, None),
    "60s (Motown / Beatles, plate and chamber)": (None, None, None, -16, -10, -12),
    "70s (Eagles / Jackson Browne, warm and smooth)": (None, None, -26, -18, None, -14),
    "80s (big, bright, gated)": (-15, -19, -20, -13, -14, -10),
    "90s Grunge (Nirvana / Pearl Jam, raw rooms)": (-19, None, -22, -10, -14, -12),
    "90s Alt Rock (Counting Crows, organic)": (-19, -22, -20, -14, -16, -12),
}
ALWAYS_DOUBLED = ("60s (Motown / Beatles, plate and chamber)",)     # ADT on the whole vocal, not just choruses
EXCITE_ROLES = ("acoustic", "mandolin", "banjo", "dobro")


def target_name(st):
    from .mixbalance import AUTO
    ms = st.get("mix_style", "Auto (from style)")
    return ms if ms in _T else AUTO.get(st.get("style"), "Natural / Americana")


def color_sends(t, st, squeezed=False):
    """Extra sends for track t: list of dict(fx, level_db, color=True)."""
    amt = st.get("color", "Normal")
    pick = ((getattr(t, "override", {}) or {}).get("color") or "Auto")
    if pick == "None":
        return []
    if pick != "Auto":          # chosen by hand in the track list: the buses you picked, whatever the style
        o = COLOR_OFFSET.get(amt, 0.0)
        want = {"Exciter": ["Exciter"], "Double": ["Double"], "Exciter + Double": ["Exciter", "Double"],
                "Grit": ["Bass Grit"]}.get(pick, [])
        auto = {x["fx"]: x["level_db"] for x in color_sends(_Auto(t), dict(st, color="Normal"), squeezed)}
        out = []
        for fx in want:
            if fx in auto:
                lvl = round(auto[fx] + o)
            else:
                row = _T.get(target_name(st), _T["Natural / Americana"])
                lvl = _level(FORCED[fx].get(t.role, FORCED[fx]["_"]) - (3.0 if squeezed else 0.0), fx, row, o)
            out.append(dict(fx=fx, level_db=lvl, color=True, chosen=True))
        return out
    if amt not in COLOR_OFFSET:
        return []
    row = _T.get(target_name(st), _T["Natural / Americana"])
    lead_x, bgv_x, ac_x, grit, lead_d, bgv_d = row
    o = COLOR_OFFSET[amt]
    out = []

    def add(fx, lv, extra=0.0):
        if lv is not None:
            out.append(dict(fx=fx, level_db=_level(lv + extra, fx, row, o), color=True))
    v = getattr(t, "variant", t.role)
    if t.role == "lead_vocal":
        add("Exciter", lead_x, -3.0 if squeezed else 0.0)
        add("Double", lead_d)
    elif t.role in ("bgv", "choir"):
        add("Exciter", bgv_x)
        add("Double", bgv_d)
    elif t.role in EXCITE_ROLES:
        if t.info.get("dark"):
            return out                        # dark on purpose (rubber bridge): no exciter on Auto
        from .strategy import bright_excess
        if bright_excess(t) >= 1.0:
            return out                        # bright as recorded: no exciter on Auto (pick it by hand if wanted)
        add("Exciter", ac_x if t.role == "acoustic" else (ac_x - 2 if ac_x is not None else None))
    elif t.role == "bass":
        if v == "synth_bass":
            add("Bass Grit", grit, -4.0)
        else:
            add("Bass Grit", grit, (-4.0 if v == "upright_bass" else 0.0) + (-5.0 if squeezed else 0.0))
    return out


class _Auto:
    """The same track seen with its Color choice on Auto (for the style's own levels)."""
    def __init__(self, t):
        self._t = t
        self.override = dict(getattr(t, "override", {}) or {}, color="Auto")

    def __getattr__(self, k):
        return getattr(self._t, k)


def fx_channels():
    """The three optional color buses (written only when the song has FX channels with these names)."""
    return [
        dict(name="Exciter", use="vocal/acoustic exciter", optional=True, plugin="Pro EQ > Red Light Distortion > Pro EQ",
             settings="Optional color bus. Pro EQ low cut 3.5 kHz (24 dB/oct) > Red Light Distortion, light drive, "
                      "100% mix > Pro EQ high cut 12 kHz. Mixed in low under the vocals and acoustics for air "
                      "and presence.",
             params=dict(kind="exciter", lowcut=3500, highcut=12000, drive=2.0, ingain=1.0, outgain=0.5)),
        dict(name="Bass Grit", use="bass harmonics", optional=True, plugin="Pro EQ > Red Light Distortion > Pro EQ",
             settings="Optional color bus (dialed by ear on Running to You). Pro EQ flat > Red Light Distortion: "
                      "Fuzz, 2 stages, In +6, Drive 6, Out -6, its own filters 200 Hz - 3.5 kHz, 100% mix > Pro EQ "
                      "low cut 200 Hz and high cut 5 kHz. The low end stays clean; the growl helps the bass read "
                      "on small speakers.",
             params=dict(kind="grit", lowcut=200, highcut=5000, drive=1.9958, ingain=1.9953, outgain=0.50119,
                         type=4, stages=1, low=200, high=3500, pre_flat=True)),
        dict(name="Double", use="vocal doubler", optional=True, plugin="Chorus (Doubler mode)",
             settings="Optional color bus. Chorus in Doubler mode: 1 voice, delay 18 ms, slow LFO (0.2 Hz, 20%), "
                      "stereo width 100%, low cut 200 Hz, high cut 8 kHz, depth 100% (wet only).",
             params=dict(kind="double", delay=18.0, lfowidth=20, lfospeed=0.2, lofreq=200, hifreq=8000)),
    ]


def chain_state(cls, old, params, pos, n_eq_before):
    """New preset text for one plugin of a color bus, or None. pos = index in the chain; n_eq_before = how many
    Pro EQs came before it (0 = the pre-EQ, 1+ = the post-EQ after the distortion)."""
    import json
    from . import proeq
    from .songwriter import _set_xml_attrs
    k = params["kind"]
    if cls == "RedlightDist" and k in ("exciter", "grit"):
        vals = dict(ingain=f"{params['ingain']:g}", drive=f"{params['drive']:g}", outgain=f"{params['outgain']:g}",
                    mix="1", low=f"{params.get('low', 20):g}", high=f"{params.get('high', 16000):g}")
        if "type" in params:            # Soft Tube 0, Hard Tube 1, Bad Tube 2, Transistor 3, Fuzz 4, Op/Amp 5
            vals.update(type=str(params["type"]), stages=str(params["stages"]))     # stages I 0, II 1, III 2
        return _set_xml_attrs(old, vals), "text"
    if cls == "Pro EQ" and k in ("exciter", "grit"):
        if n_eq_before == 0 and params.get("pre_flat"):
            d = proeq.build_data(dict(bands=[]))                # the distortion's own filters do the band-limiting
        elif n_eq_before == 0:
            d = proeq.build_data(dict(bands=[], lowcut=params["lowcut"]))
            d["parameters"]["lowcut"]["lcslope"] = 2.0          # steeper than the default 12 dB/oct
        else:
            d = proeq.build_data(dict(bands=[], lowcut=params["lowcut"]) if params.get("pre_flat") else dict(bands=[]))
            if params.get("pre_flat"):
                d["parameters"]["lowcut"]["lcslope"] = 2.0
            d["parameters"]["highcut"].update(hcactive=1.0, hcfreq=float(params["highcut"]), hcslope=1.0)
        return json.dumps(d, indent="\t"), "json"
    if cls == "Chorus" and k == "double":
        return _set_xml_attrs(old, dict(mode="0", voices="1", depth="1", delay0=f"{params['delay']:g}",
                                        lfowidth=f"{params['lfowidth']:g}", lfospeed=f"{params['lfospeed']:g}",
                                        width="1", lofreq=f"{params['lofreq']:g}",
                                        hifreq=f"{params['hifreq']:g}")), "text"
    return None
