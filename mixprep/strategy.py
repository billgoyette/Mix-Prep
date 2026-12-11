"""Turn analysis + user settings into a starting-point mix script."""
import math

import numpy as np

from .roles import ROLES

STYLES = ["Country", "Folk", "Americana", "Praise & Worship", "Pop", "Rock", "Ballad"]
DYNAMICS = ["Natural", "Balanced", "Controlled", "Punchy"]
FEELS = ["Laid-back", "Steady", "Driving"]
VOCALS = ["Upfront", "Balanced", "Blended"]
PANNING = ["Natural stage", "Wide", "LCR", "Narrow"]
SPACES = ["Dry", "Intimate", "Room", "Spacious", "Big"]
DELAYS = ["Minimal", "Slapback", "Rhythmic", "Ambient"]

DEFAULTS = dict(style="Country", dynamics="Balanced", feel="Steady", vocal="Upfront",
                panning="Natural stage", space="Room", delay="Rhythmic", bpm=None)

# Fat Channel XT (Standard EQ) usable ranges, kept conservative
FC_BANDS = {1: (30, 500), 2: (60, 2000), 3: (300, 8000), 4: (1000, 18000)}
VOCAL_REF_LUFS = -20.0


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def fmt_hz(f):
    return f"{f / 1000:.1f} kHz" if f >= 1000 else f"{f:.0f} Hz"


def fmt_pan(p):
    p = int(round(p))
    return "C" if p == 0 else (f"L{-p}" if p < 0 else f"R{p}")


def note_ms(bpm, frac):
    return 60000.0 / bpm * frac


# ------------------------------------------------------------------ global
def build_fx_channels(st, bpm):
    space = st["space"]
    decay = {"Dry": 0.6, "Intimate": 0.9, "Room": 1.3, "Spacious": 1.9, "Big": 2.7}[space]
    if st["style"] in ("Praise & Worship", "Ballad"):
        decay *= 1.2
    pre = clamp(note_ms(bpm, 1 / 16) / 4, 10, 45) if bpm else 25
    fx = [
        dict(name="Verb A (vocal plate)", plugin="Room Reverb or Open Air (plate IR)",
             settings=f"Decay {decay * 0.85:.1f} s, pre-delay {pre:.0f} ms, low cut 250 Hz, high cut 8 kHz, 100% wet"),
        dict(name="Verb B (room/hall)", plugin="Room Reverb",
             settings=f"Decay {decay:.1f} s, pre-delay {pre * 0.6:.0f} ms, low cut 200 Hz, high cut 7 kHz, 100% wet"),
    ]
    d = st["delay"]
    if bpm:
        q, dq, e = note_ms(bpm, 1), note_ms(bpm, 0.75), note_ms(bpm, 0.5)
    else:
        q = dq = e = None
    if d == "Slapback":
        fx.append(dict(name="Delay A (slap)", plugin="Analog Delay",
                       settings="Time 110 ms (90-130 to taste), feedback 0-10%, low cut 300 Hz, high cut 4 kHz, 100% wet"))
    if d in ("Rhythmic", "Minimal", "Ambient", "Slapback"):
        fb = {"Minimal": 15, "Slapback": 18, "Rhythmic": 25, "Ambient": 40}[d]
        fx.append(dict(name="Delay B (1/4)", plugin="Analog Delay (tempo sync)",
                       settings=f"1/4 note{f' = {q:.0f} ms' if q else ''}, feedback {fb}%, low cut 250 Hz, high cut 5 kHz, 100% wet"))
    if d in ("Rhythmic", "Ambient"):
        fx.append(dict(name="Delay C (dotted 1/8)", plugin="Analog Delay (tempo sync)",
                       settings=f"Dotted 1/8{f' = {dq:.0f} ms' if dq else ''}, feedback {20 if d == 'Rhythmic' else 35}%, "
                                f"low cut 300 Hz, high cut 4.5 kHz, 100% wet; try it into Verb B"))
    return fx


# ------------------------------------------------------------------ per track
def _hpf(t):
    lo, hi = t.info["hpf"]
    content = t.m["low_3pct_hz"] * 0.7
    f = clamp(content, lo, hi)
    if t.role in ("bass", "kick", "drums") and t.m["fundamental_hz"] > 0:
        f = min(f, t.m["fundamental_hz"] * 0.7)
    return round(max(f, 20) / 5) * 5


def _comp1(t, st, bpm):
    dyn = st["dynamics"]
    spread = t.m["spread"]
    if dyn == "Natural" and spread < 5 and t.role not in ("lead_vocal", "bass"):
        return None
    gr = {"Natural": 2.5, "Balanced": 4.0, "Controlled": 6.0, "Punchy": 4.5}[dyn]
    if t.role in ("room", "overheads", "hats"):
        gr *= 0.6
    ratio = 2.0 if spread < 6 else 3.0 if spread < 10 else 4.0 if spread < 15 else 5.0
    ratio += {"Natural": -0.5, "Balanced": 0, "Controlled": 1.0, "Punchy": 0.5}[dyn]
    ratio = clamp(ratio, 1.5, 8)
    ref = t.m["level_p90"]
    if t.info["family"] == "drums":
        ratio = {"Natural": 3.0, "Balanced": 4.0, "Controlled": 4.0, "Punchy": 4.0}[dyn]
        ref = t.m["level_p98"]
    thr = ref - gr / (1 - 1 / ratio)
    thr = clamp(thr, -50, -2)
    att = {"lead_vocal": 8, "bgv": 12, "bass": 25, "kick": 25, "snare": 15, "toms": 20, "drums": 25,
           "acoustic": 18, "mandolin": 15, "banjo": 15, "electric": 15, "lead_guitar": 15, "piano": 20,
           "pad": 30, "organ": 30, "strings": 30, "choir": 25}.get(t.role, 20)
    if dyn == "Punchy":
        att *= 1.5
    if bpm:
        rel = note_ms(bpm, 0.5 if st["feel"] != "Laid-back" else 1.0)
        if st["feel"] == "Driving":
            rel *= 0.75
    else:
        rel = {"Laid-back": 250, "Steady": 160, "Driving": 110}[st["feel"]]
    if t.role in ("pad", "organ", "strings", "choir"):
        rel *= 1.6
    rel = clamp(rel, 40, 800)
    return dict(threshold=round(thr, 1), ratio=round(ratio, 1), attack=round(att / 1000, 4),
                release=round(rel / 1000, 3), gain=round(gr * 0.5, 1), gr=gr)


def _comp2_text(t, st, bpm):
    dyn = st["dynamics"]
    wants = {
        "Natural": ("lead_vocal",),
        "Balanced": ("lead_vocal", "bgv", "bass", "acoustic"),
        "Controlled": ("lead_vocal", "bgv", "bass", "acoustic", "electric", "piano", "mandolin", "banjo", "steel",
                       "dobro", "fiddle", "snare", "kick", "drums"),
        "Punchy": ("lead_vocal", "bass", "kick", "snare", "drums"),
    }[dyn]
    if t.role not in wants:
        return None
    if dyn == "Punchy" and t.info["family"] == "drums":
        c = dict(threshold=round(clamp(t.m["level_p90"] - 14, -50, -6), 1), ratio=6.0, knee=3.0, attack_ms=1.0,
                 release_ms=80.0, makeup=4.0, mix=0.3, lookahead=False)
        return ("Compressor (parallel)", f"Threshold {c['threshold']} dB, 6:1, attack 1 ms, release 80 ms, "
                f"makeup +4 dB, Mix 30% for punch", c)
    rel = clamp(note_ms(bpm, 1.0), 150, 600) if bpm else 300
    c = dict(threshold=round(clamp(t.m["level_p50"] + 1, -50, -3), 1), ratio=2.0, knee=6.0, attack_ms=30.0,
             release_ms=round(rel), makeup=1.0, mix=1.0, sc_filter=True, sc_low=80.0, sc_high=20000.0)
    return ("Compressor", f"Threshold {c['threshold']} dB, 2:1, soft knee, attack 30 ms, release {c['release_ms']:.0f} ms, "
            f"makeup +1 dB, sidechain low cut 80 Hz. Glue/leveling after EQ, 1-2 dB GR.", c)


def plan_track(t, ctx):
    st, bpm = ctx["settings"], ctx["bpm"]
    r = dict(name=t.name, file=t.path, role=t.role, role_label=t.info["label"], bus=t.info["bus"],
             stereo=bool(t.is_stereo), measures={k: round(v, 2) for k, v in t.m.items()},
             zones={k: round(v, 1) for k, v in t.zones.items()}, stages=[], notes=[], dynamic_eq=[],
             eq_candidates=[], fat={})
    # HPF
    hpf = _hpf(t)
    r["fat"]["hpf"] = hpf
    r["stages"].append(dict(stage="HPF", plugin="Fat Channel HPF",
                            setting=f"{hpf} Hz",
                            why=f"Lowest useful content starts near {fmt_hz(t.m['low_3pct_hz'])}"
                                + (f"; fundamental around {fmt_hz(t.m['fundamental_hz'])}" if t.role in ("bass", "kick") else "")))
    # gate for close drum mics with bleed
    if t.role in ("toms",) or (t.role in ("kick", "snare") and t.m["level_p10"] < t.m["level_p90"] - 25):
        g_thr = clamp(t.m["level_p10"] + 6, -60, -10)
        r["fat"]["gate"] = dict(threshold=g_thr, range=-12 if t.role != "toms" else -20,
                                expander=t.role != "toms", attack=0.0005, release=0.12)
        r["stages"].append(dict(stage="Gate/Expander", plugin="Fat Channel Gate",
                                setting=f"{'Gate' if t.role == 'toms' else 'Expander'} threshold {g_thr:.0f} dB, "
                                        f"range {r['fat']['gate']['range']} dB",
                                why="Quiet passages between hits sit far below the hits (bleed control)"))
    # Comp 1
    c1 = _comp1(t, st, bpm)
    if c1:
        r["fat"]["comp"] = c1
        r["stages"].append(dict(stage="Comp 1", plugin="Fat Channel Compressor",
                                setting=f"Threshold {c1['threshold']} dB, {c1['ratio']}:1, attack {c1['attack'] * 1000:.0f} ms, "
                                        f"release {c1['release'] * 1000:.0f} ms, gain +{c1['gain']} dB",
                                why=f"Level spread {t.m['spread']:.1f} dB in active parts; aiming ~{c1['gr']:.0f} dB on peaks"))
    else:
        r["stages"].append(dict(stage="Comp 1", plugin="-", setting="Off",
                                why=f"Already even (spread {t.m['spread']:.1f} dB) for a {st['dynamics'].lower()} mix"))
    # EQ candidates (corrective + tone); conflicts added later
    z = t.zones
    if t.role not in ("bass", "kick", "drums", "toms") and z["lowmid"] > z["mid"] + 4:
        amt = -clamp((z["lowmid"] - z["mid"] - 4) * 0.6 + 2, 2, 5)
        r["eq_candidates"].append(dict(freq=300, gain=round(amt, 1), q=0.9, prio=70,
                                       why=f"Low-mid build-up ({z['lowmid']:.0f} vs mid {z['mid']:.0f} dB re total): mud"))
    if t.role == "kick" and z["lowmid"] > z["low"] - 6:
        r["eq_candidates"].append(dict(freq=380, gain=-3, q=1.4, prio=65, why="Boxy kick resonance region"))
    tonal = t.role in ("lead_vocal", "bgv", "bass", "steel", "lead_guitar", "fiddle", "harmonica", "choir", "strings", "pad", "organ")
    static_n = 0
    for res in t.resonances:
        if res["excess_db"] < 6:
            continue
        need = 0.8 if tonal else 0.5
        if res["steady"] >= need and static_n < 2:
            static_n += 1
            r["eq_candidates"].append(dict(freq=res["freq"], gain=-round(clamp(res["excess_db"] * 0.3, 2, 4), 1), q=4.0,
                                           prio=80, why=f"Steady ringing peak at {fmt_hz(res['freq'])} "
                                                        f"(+{res['excess_db']:.1f} dB over neighbors)"))
        elif len(r["dynamic_eq"]) < 2:
            r["dynamic_eq"].append(dict(freq=res["freq"], range_db=-round(clamp(res["peak_excess_db"] * 0.5, 2, 6), 1), q=4.0,
                                        key="self", why=f"Ring at {fmt_hz(res['freq'])} that comes and goes"))
    # tone shaping by role/style/settings
    vf = st["vocal"]
    if t.role == "lead_vocal":
        need = 2.5 if vf == "Upfront" else 1.5 if vf == "Balanced" else 0.0
        if need and z["uppermid"] < z["mid"] - 3:
            r["eq_candidates"].append(dict(freq=3500, gain=need, q=0.8, prio=55, why="Presence for intelligibility"))
        if st["style"] in ("Folk", "Country", "Americana", "Praise & Worship", "Pop", "Ballad") and z["air"] < -28:
            r["eq_candidates"].append(dict(freq=10000, gain=1.5, q=0.7, shelf=True, prio=40, why="A little air"))
    if t.role == "acoustic" and st["style"] in ("Folk", "Country", "Americana", "Praise & Worship", "Ballad") and z["air"] < -26:
        r["eq_candidates"].append(dict(freq=10000, gain=1.5, q=0.7, shelf=True, prio=40, why="Sparkle on strums"))
    if t.role == "bass" and z["mid"] < -20:
        r["eq_candidates"].append(dict(freq=800, gain=2.0, q=1.0, prio=45,
                                       why="Bass definition so it reads on small speakers"))
    if t.role in ("mandolin", "banjo", "acoustic", "dobro") and z["uppermid"] > z["mid"] + 2:
        r["dynamic_eq"].append(dict(freq=3000, range_db=-3.0, q=1.2, key="self",
                                    why="Pick harshness in 2-5 kHz rises above the mids on hard strums"))
    if t.role in ("electric", "lead_guitar") and z["uppermid"] > z["mid"] + 1:
        r["eq_candidates"].append(dict(freq=3200, gain=-2.0, q=1.2, prio=50, why="Fizz/harsh upper mids"))
    return r


def _assign_fat_eq(r):
    """Place EQ candidates onto Fat Channel's 4 bands; overflow goes to Pro EQ notes."""
    merged = []
    for c in sorted(r["eq_candidates"], key=lambda c: -c["prio"]):
        hit = next((m for m in merged if abs(math.log2(m["freq"] / c["freq"])) < 1 / 3), None)
        if hit is None:
            merged.append(dict(c))
        elif (hit["gain"] < 0) == (c["gain"] < 0):
            hit["gain"] = round(clamp(hit["gain"] + c["gain"] * 0.5, -5, 3), 1)
            hit["q"] = min(hit.get("q", 0.8), c.get("q", 0.8))
            if c["why"] not in hit["why"]:
                hit["why"] += "; " + c["why"]
        # opposite-sign move at the same spot: keep the higher-priority one only
    used, placed, overflow = set(), [], []
    for c in merged:
        opts = [b for b in (1, 2, 3, 4) if b not in used and FC_BANDS[b][0] <= c["freq"] <= FC_BANDS[b][1]]
        if c.get("shelf"):
            opts = [b for b in opts if b in (1, 4)] or opts
        # prefer the band whose range centre is nearest in log frequency
        opts.sort(key=lambda b: abs(math.log(c["freq"] / math.sqrt(FC_BANDS[b][0] * FC_BANDS[b][1]))))
        if opts:
            b = opts[0]
            used.add(b)
            placed.append(dict(band=b, freq=round(c["freq"]), gain=c["gain"], q=c.get("q", 0.8),
                               shelf=bool(c.get("shelf")), why=c["why"]))
        else:
            overflow.append(c)
    r["fat"]["eq"] = sorted(placed, key=lambda b: b["band"])
    names = {1: "LF", 2: "LMF", 3: "HMF", 4: "HF"}
    if placed:
        txt = "; ".join(f"{names[b['band']]} {b['gain']:+.1f} dB @ {fmt_hz(b['freq'])} "
                        f"{'shelf' if b['shelf'] else 'Q ' + format(b['q'], '.1f')}" for b in r["fat"]["eq"])
        why = " | ".join(b["why"] for b in r["fat"]["eq"])
        r["stages"].append(dict(stage="EQ", plugin="Fat Channel EQ", setting=txt, why=why))
    else:
        r["stages"].append(dict(stage="EQ", plugin="-", setting="Flat", why="No problems found; balance looks right for the role"))
    r["eq_overflow"] = overflow
    for c in overflow:
        r["notes"].append(f"Extra EQ (in the Pro EQ 'Fix' preset): {c['gain']:+.1f} dB @ {fmt_hz(c['freq'])} - {c['why']}")
    # move stage EQ to sit after Comp 1 in list order
    order = {"HPF": 0, "Gate/Expander": 1, "Comp 1": 2, "EQ": 3}
    r["stages"].sort(key=lambda s: order.get(s["stage"], 9))


def apply_conflicts(recs, tracks, conflicts, st):
    by_name = {r["name"]: r for r in recs}
    shown = []
    for c in conflicts:
        a, b = tracks[c["ai"]], tracks[c["bi"]]
        ra, rb = by_name[a.name], by_name[b.name]
        if c.get("kind") == "kick_bass":
            if c["score"] > 0.35:
                bpm = st.get("_bpm")
                rel = round(clamp(note_ms(bpm, 0.25) * 0.6, 50, 120)) if bpm else 80
                thr = round(clamp(a.m["level_p98"] - 10, -50, -6), 1)
                rb["ducking"] = rb.get("ducking", []) + [dict(
                    source=a.name, plugin="Compressor (sidechain from kick)",
                    comp=dict(threshold=thr, ratio=4.0, knee=3.0, attack_ms=1.0, release_ms=rel, makeup=0.0,
                              sc_filter=True, sc_low=30.0, sc_high=150.0, lookahead=True, mix=1.0),
                    setting=f"Threshold {thr} dB, 4:1, attack 1 ms, release {rel} ms, look ahead, sidechain filter 30-150 Hz; "
                            f"adjust threshold for 2-3 dB reduction on kick hits",
                    why=f"Bass is sounding on {c['score'] * 100:.0f}% of kick hits at 40-125 Hz")]
                shown.append(dict(c, action=f"Duck {b.name} from {a.name} (sidechain)"))
            continue
        if c["score"] < 0.35:
            continue
        if {a.role, b.role} in ({"kick", "bass"}, {"drums", "bass"}):
            continue
        win, lose = (a, b) if a.info["priority"] >= b.info["priority"] else (b, a)
        rw, rl = by_name[win.name], by_name[lose.name]
        persistent = c["overlap"] > 0.5 and c["score"] > 0.5
        amt = -round(clamp(1.5 + (c["score"] - 0.35) * 6, 1.5, 4.0), 1)
        if lose.role == win.role:
            # two of the same part: separate with panning, not EQ
            shown.append(dict(c, action=f"Same role - separate by panning {win.name} / {lose.name} opposite"))
            rl["pan_away_from"] = win.name
            continue
        if persistent:
            rl["eq_candidates"].append(dict(freq=c["center"], gain=amt, q=1.4, prio=60,
                                            why=f"Make room for {win.name} at {fmt_hz(c['center'])} (complementary)"))
            if win.role in ("lead_vocal", "lead_guitar", "bass", "kick") and st["vocal"] != "Blended":
                rw["eq_candidates"].append(dict(freq=c["center"], gain=1.0, q=1.4, prio=30,
                                                why=f"Complement to the cut on {lose.name}"))
            action = f"Static complementary EQ: {lose.name} {amt} dB @ {fmt_hz(c['center'])}"
        elif win.role in ("lead_vocal", "lead_guitar", "steel", "fiddle", "harmonica") and c["score"] >= 0.45:
            rl["dynamic_eq"].append(dict(freq=c["center"], range_db=amt - 1, q=1.4, key=win.name,
                                         why=f"Duck only when {win.name} plays"
                                             + (f" (sections {', '.join(c['sections'])})" if c["sections"] else "")))
            action = f"Dynamic EQ on {lose.name} keyed from {win.name} @ {fmt_hz(c['center'])}"
            if win.role == "lead_vocal" and lose.info["family"] in ("keys",) and lose.role in ("pad", "strings", "choir", "organ"):
                thr = round(clamp(win.m["level_p50"] - 2, -50, -6), 1)
                rl["ducking"] = rl.get("ducking", []) + [dict(
                    source=win.name, plugin="Compressor (sidechain from lead vocal)",
                    comp=dict(threshold=thr, ratio=2.0, knee=6.0, attack_ms=10.0, release_ms=250.0, makeup=0.0,
                              sc_filter=True, sc_low=300.0, sc_high=4000.0, lookahead=False, mix=1.0),
                    setting=f"Threshold {thr} dB, 2:1, attack 10 ms, release 250 ms, sidechain filter 300 Hz-4 kHz; "
                            f"1-2 dB reduction when the vocal sings",
                    why="Pads step back under the vocal and swell back in the gaps")]
        else:
            action = "Minor/occasional overlap - leave it, or handle with panning"
        shown.append(dict(c, action=action))
    return shown


def _transient_stage(r, t, st):
    out = []
    if t.info["family"] == "vocal" or t.role in ("lead_vocal", "bgv"):
        s = t.sibilance
        if s["events_per_min"] > 2 or s["ratio_db"] > -2:
            depth = clamp(3 + s["events_per_min"] / 10, 3, 8)
            out.append(f"De-ess: Pro EQ dynamic band {fmt_hz(s['freq'])}, Q 2, range -{depth:.0f} dB "
                       f"(~{s['events_per_min']:.0f} esses/min); or your Vocal Strip de-esser")
    if t.m["transient_db"] > 12 and t.role in ("acoustic", "mandolin", "banjo", "dobro", "piano", "percussion"):
        out.append(f"Soften pick/attack peaks ({t.m['transient_db']:.0f} dB spikes): fast Compressor 1 ms attack, "
                   f"4:1, 1-2 dB GR on peaks only (or the Tamer plug-in)")
    if t.role in ("kick", "snare") and st["dynamics"] == "Punchy" and t.m["transient_db"] < 8:
        out.append("Attack is soft for a punchy mix: slower Comp 1 attack (30 ms) to let the hit through")
    for d in r["dynamic_eq"]:
        key = "itself" if d["key"] == "self" else d["key"] + " (sidechain)"
        out.append(f"Dynamic EQ: {fmt_hz(d['freq'])}, Q {d['q']}, range {d['range_db']} dB, keyed from {key} - {d['why']}")
    return out


def _proeq_plans(r, t, tracks_by_name):
    """Pro EQ presets: one for this track's own fixes, one per sidechain key source."""
    own = []
    for c in r.get("eq_overflow", []):
        own.append(dict(freq=round(c["freq"]), gain=c["gain"], q=c.get("q", 1.0), shelf=bool(c.get("shelf")), why=c["why"]))
    s_ = t.sibilance
    if (t.info["family"] == "vocal") and (s_["events_per_min"] > 2 or s_["ratio_db"] > -2):
        depth = clamp(3 + s_["events_per_min"] / 10, 3, 8)
        own.append(dict(freq=round(s_["freq"]), gain=0.0, q=2.0, dynamic=True,
                        threshold=round(clamp(t.m["level_p90"] - 18, -60, -10), 1), range=-round(depth, 1),
                        why="De-esser"))
    keyed = {}
    for d in r["dynamic_eq"]:
        if d["key"] == "self":
            own.append(dict(freq=round(d["freq"]), gain=0.0, q=d["q"], dynamic=True,
                            threshold=round(clamp(t.m["level_p50"] - 8, -60, -10), 1), range=d["range_db"], why=d["why"]))
        else:
            src = tracks_by_name.get(d["key"])
            thr = round(clamp((src.m["level_p50"] if src else t.m["level_p50"]) - 8, -60, -10), 1)
            keyed.setdefault(d["key"], []).append(dict(freq=round(d["freq"]), gain=0.0, q=d["q"], dynamic=True,
                                                       threshold=thr, range=d["range_db"], why=d["why"]))
    from .proeq import assign_bands
    plans = []
    if own:
        own.sort(key=lambda m: (not m.get("shelf"), not m.get("dynamic"), m["freq"]))
        plans.append(dict(kind="Fix", sidechain=None, bands=assign_bands(own)))
    for k, moves in keyed.items():
        plans.append(dict(kind="Duck from " + k, sidechain=k, bands=assign_bands(moves)))
    return plans


def _mod(t, st):
    m = t.info["mod"]
    if m == "rotary":
        return "Rotor, slow speed (skip if the B-3X Leslie is already on)"
    if m == "ensemble" or (t.role in ("pad", "strings") and st["style"] in ("Praise & Worship", "Ballad")):
        return "Chorus, slow rate, wide stereo, 20-30% mix"
    if m == "chorus" and st["style"] in ("Pop", "Praise & Worship", "Ballad"):
        return "Chorus, slow rate, low depth, 20% mix (clean parts only)"
    return None


def _sends(t, st):
    space = st["space"]
    base = {"Dry": -30, "Intimate": -24, "Room": -20, "Spacious": -16, "Big": -13}[space]
    wv = t.info["reverb"]
    sends = []
    if wv > 0:
        lvl = base + 20 * math.log10(wv)
        if t.role == "lead_vocal" and st["vocal"] == "Upfront":
            lvl -= 3
        if st["vocal"] == "Upfront" and t.role != "lead_vocal":
            lvl += 1
        target = "Verb A (vocal plate)" if t.info["family"] == "vocal" or t.role == "snare" else "Verb B (room/hall)"
        sends.append(dict(fx=target, level_db=round(lvl)))
    wd = t.info["delay"]
    d = st["delay"]
    if wd > 0 and not (d == "Minimal" and t.role != "lead_vocal"):
        dbase = {"Minimal": -24, "Slapback": -18, "Rhythmic": -17, "Ambient": -15}[d]
        lvl = dbase + 20 * math.log10(wd)
        if d == "Slapback" and t.role in ("lead_vocal", "electric", "lead_guitar", "steel"):
            sends.append(dict(fx="Delay A (slap)", level_db=round(lvl)))
        elif d in ("Rhythmic", "Ambient") and t.role in ("lead_guitar", "steel", "electric", "piano", "dobro", "mandolin"):
            sends.append(dict(fx="Delay C (dotted 1/8)", level_db=round(lvl)))
        else:
            sends.append(dict(fx="Delay B (1/4)", level_db=round(lvl - 2)))
    return sends


def _levels(recs, tracks, st):
    lead = [t for t in tracks if t.role == "lead_vocal"]
    style = st["style"]
    for r, t in zip(recs, tracks):
        rel = t.info["level"]
        if st["vocal"] == "Upfront" and t.role != "lead_vocal":
            rel -= 2.0
        elif st["vocal"] == "Blended" and t.role != "lead_vocal":
            rel += 1.5
        if style in ("Country", "Folk", "Americana") and t.role in ("acoustic", "steel", "fiddle", "mandolin", "banjo", "dobro"):
            rel += 1.0
        if style == "Rock" and t.role in ("electric", "lead_guitar", "kick", "snare", "drums"):
            rel += 1.5
        if style == "Praise & Worship" and t.role in ("pad", "piano", "strings", "choir"):
            rel += 1.5
        if style == "Pop" and t.role in ("kick", "bass"):
            rel += 1.0
        if not lead:
            rel += 0  # levels then relative to an imagined vocal at the reference
        target = VOCAL_REF_LUFS + rel
        gain = target - t.m["lufs"]
        if "comp" in r["fat"]:
            gain -= r["fat"]["comp"]["gain"] * 0.5
        r["target_lufs"] = round(target, 1)
        r["fader_db"] = round(clamp(gain, -30, 15), 1)
        if abs(gain) > 12:
            r["notes"].append(f"Needs {gain:+.0f} dB: set this at the input gain/clip gain, keep the fader near 0")


def _pans(recs, tracks, st):
    strat = st["panning"]
    side = {"Natural stage": 50, "Wide": 80, "LCR": 100, "Narrow": 30}[strat]
    free = {"Natural stage": 35, "Wide": 60, "LCR": 100, "Narrow": 20}[strat]
    balance = 0.0
    by_role = {}
    for r, t in zip(recs, tracks):
        by_role.setdefault(t.role, []).append((r, t))
    for r, t in zip(recs, tracks):
        pz = t.info["pan"]
        if pz == "center" or (pz == "wide" and t.is_stereo):
            r["pan"] = 0
            r["pan_note"] = "Stereo track: keep its width, pan centered" if t.is_stereo and pz == "wide" else "Anchor in the center"
            continue
    # pairs / groups of the same role
    for role, items in by_role.items():
        pz = ROLES[role]["pan"]
        if pz == "center":
            continue
        mono = [(r, t) for r, t in items if not (pz == "wide" and t.is_stereo)]
        if not mono:
            continue
        amt = side if pz in ("side", "wide") else free
        if len(mono) == 1:
            r, t = mono[0]
            sign = -1 if t.side == "L" else 1 if t.side == "R" else (1 if balance <= 0 else -1)
            r["pan"] = sign * amt
            r["pan_note"] = "Placed to balance the other parts" if not t.side else f"Named {t.side} side"
            balance += sign
        else:
            n = len(mono)
            for k, (r, t) in enumerate(mono):
                if t.side:
                    sign = -1 if t.side == "L" else 1
                    pos = amt
                else:
                    sign = -1 if k % 2 == 0 else 1
                    pos = amt if n <= 2 else amt * (1 - 0.35 * (k // 2))
                r["pan"] = sign * round(pos)
                r["pan_note"] = f"Spread with the other {ROLES[role]['label'].lower()} parts"
    # anything pointed away from a partner
    by_name = {r["name"]: r for r in recs}
    for r in recs:
        p = r.get("pan_away_from")
        if p and p in by_name and by_name[p].get("pan", 0) != 0 and r.get("pan", 0) == by_name[p].get("pan"):
            r["pan"] = -r["pan"]
            r["pan_note"] = f"Opposite {p} to separate them"
    for r in recs:
        r.setdefault("pan", 0)
        r.setdefault("pan_note", "")
        r["pan_text"] = fmt_pan(r["pan"])
        r["pan_value"] = round(0.5 + r["pan"] / 200.0, 3)   # Studio Pro scripting scale 0..1


def build_plan(result, settings):
    st = dict(DEFAULTS)
    st.update({k: v for k, v in settings.items() if v not in (None, "")})
    tracks = result["tracks"]
    bpm = st.get("bpm") or result.get("bpm_estimate")
    bpm_source = "entered" if st.get("bpm") else ("estimated" if bpm else "unknown")
    st["_bpm"] = bpm
    ctx = dict(settings=st, bpm=bpm)
    recs = [plan_track(t, ctx) for t in tracks]
    conflicts = apply_conflicts(recs, tracks, result["conflicts"], st)
    for r, t in zip(recs, tracks):
        _assign_fat_eq(r)
        c2 = _comp2_text(t, st, bpm)
        r["comp2"] = c2[2] if c2 else None
        r["stages"].append(dict(stage="Comp 2", plugin=c2[0] if c2 else "-",
                                setting=c2[1] if c2 else "Off", why="" if c2 else "Not needed for this role/dynamics"))
        r["proeq"] = _proeq_plans(r, t, {x.name: x for x in tracks})
        tx = _transient_stage(r, t, st)
        r["stages"].append(dict(stage="Transient / Sibilance / Harshness",
                                plugin="Pro EQ (dynamic) / Compressor" if tx else "-",
                                setting=" | ".join(tx) if tx else "None needed", why=""))
        m = _mod(t, st)
        r["stages"].append(dict(stage="Mod FX", plugin=m.split(",")[0] if m else "-", setting=m or "None", why=""))
        r["sends"] = _sends(t, st)
        dl = [s for s in r["sends"] if s["fx"].startswith("Delay")]
        rv = [s for s in r["sends"] if s["fx"].startswith("Verb")]
        r["stages"].append(dict(stage="Delay", plugin="Send" if dl else "-",
                                setting=", ".join(f"{s['fx']} at {s['level_db']} dB" for s in dl) or "None", why=""))
        r["stages"].append(dict(stage="Reverb", plugin="Send" if rv else "-",
                                setting=", ".join(f"{s['fx']} at {s['level_db']} dB" for s in rv) or "None", why=""))
        r.setdefault("ducking", [])
    _levels(recs, tracks, st)
    _pans(recs, tracks, st)
    for r in recs:
        r["stages"].append(dict(stage="Pan", plugin="Channel pan", setting=r["pan_text"], why=r["pan_note"]))
        r["stages"].append(dict(stage="Level", plugin="Fader", setting=f"{r['fader_db']:+.1f} dB",
                                why=f"Measured {r['measures']['lufs']:.1f} LUFS -> target {r['target_lufs']:.1f} LUFS"))
        r.pop("eq_candidates", None)
        r.pop("eq_overflow", None)
    st.pop("_bpm", None)
    return dict(settings=st, bpm=bpm, bpm_source=bpm_source, fx_channels=build_fx_channels(st, bpm),
                tracks=recs, conflicts=conflicts, skipped=result.get("skipped", []), sections=result["sections"],
                activity=np.asarray(result["activity"]).tolist(), block_s=result["block_s"])
