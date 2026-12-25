"""Turn analysis + user settings into a starting-point mix script."""
import math

import numpy as np

from .mixbalance import MIX_STYLE_CHOICES, balance
from .vibes import VIBES
from .roles import ROLES

STYLES = ["Country", "Folk", "Alt Folk", "Americana", "Praise & Worship", "Pop", "Indie Pop", "Rock", "Ballad",
          "Hip-Hop / Trap"]
DYNAMICS = ["Light", "Natural", "Balanced", "Controlled", "Punchy"]
FEELS = ["Laid-back", "Steady", "Driving"]
VOCALS = ["Upfront", "Balanced", "Blended"]
PANNING = ["Natural stage", "Wide", "LCR", "Narrow"]
SPACES = ["Dry", "Intimate", "Room", "Spacious", "Big"]
DELAYS = ["Minimal", "Slapback", "Rhythmic", "Ambient"]
REVERB_A = ["As in the song", "Mixverb", "Studio Verb"]          # the plug-in that plays on Reverb A (vocal plate)
BY_VIBE = "Room Reverb (picked by vibe)"
REVERB_B = ["As in the song", "Mixverb", "Room Reverb", BY_VIBE]       # and on Reverb B (the band's room or hall)
REVERB_BLEND = ["As in the song", "Mixverb", "Room Reverb", BY_VIBE]   # and on Blend (the short glue room)

# Room Reverb's room for each kind of space a vibe asks for: (type, size in metres, what it is). Types: 0 S. Room,
# 1 Room, 2 M. Hall, 3 L. Hall. Starting points to judge by ear; the user's Length and Pre trims are kept.
ROOMS = {
    "small studio room": (0, 6.0, "S. Room, 6 m"),
    "live room": (1, 9.0, "Room, 9 m"),
    "wood room": (1, 11.0, "Room, 11 m"),
    "echo chamber": (1, 8.0, "Room, 8 m"),
    "smooth hall": (2, 16.0, "M. Hall, 16 m"),
    "big hall": (3, 25.0, "L. Hall, 25 m"),
}
SPACE_ROOM = {"Dry": (0, 5.0, 0.55), "Intimate": (0, 7.0, 0.5), "Room": (1, 12.0, 0.4),
              "Spacious": (2, 18.0, 0.35), "Big": (3, 25.0, 0.3)}
TYPE_NAME = ["S. Room", "Room", "M. Hall", "L. Hall"]


def room_for(st, vibe_spec=None):
    """Room Reverb settings for Reverb B: from the era vibe's room if there is one, else from Space."""
    space = st.get("space", "Room")
    scale = {"Dry": 0.8, "Intimate": 0.9, "Room": 1.0, "Spacious": 1.15, "Big": 1.3}.get(space, 1.0)
    big = 1.15 if st.get("style") in ("Praise & Worship", "Ballad") else 1.0
    if vibe_spec and vibe_spec[0] in ROOMS:
        t, m, _ = ROOMS[vibe_spec[0]]
        damp = vibe_spec[2]
        why = f"{vibe_spec[0]} (the vibe)"
    else:
        t, m, damp = SPACE_ROOM.get(space, SPACE_ROOM["Room"])
        why = f"Space {space}"
    size = round(min(30.0, max(3.0, m * scale * big)), 1)
    return dict(type=t, size=size, damp=round(damp, 2), why=why)


BLEND_ROOM = dict(type=0, size=5.0, damp=0.5, why="a small damped room - glue, not a room you hear")
# a drum mix's loudest moments vs the lead vocal's: set by ear on a real song (Running to You, EZdrummer mix -
# right at 5.5 dB under; Mix Prep's +6 dB more was clearly too hot)
KIT_UNDER_LEAD = -5.5
TRACKED = ["Raw", "Played parts pre-processed", "All pre-processed"]
# parts usually recorded through a mic/DI chain (where a tracking compressor lives), not virtual instruments
LIVE_ROLES = ("lead_vocal", "bgv", "choir", "acoustic", "electric", "lead_guitar", "mandolin", "banjo", "dobro",
              "steel", "fiddle", "harmonica", "shaker", "tambourine", "percussion")


def pre_squeezed(t, st):
    """Pre-processed: recorded through outboard compression/EQ, or a VST preset that already has its own -
    only light leveling, half-strength sound-shaping EQ and no brightening lifts here; the mix-fit moves stay.
    The track list's 'Pre-processed' box decides per track; without it, the global setting and the role do."""
    ov = getattr(t, "override", {}) or {}
    if "squeezed" in ov:
        return bool(ov["squeezed"])
    if t.info.get("self_compressed"):      # distorted guitar, synth bass, loops: squeezed by nature
        return True
    g = str(st.get("tracked_comp", "Raw"))
    if g.startswith("All"):
        return True
    if g.startswith("Played") or g.startswith("Yes"):       # "Yes" = setting saved by 0.18.4/0.18.5
        return t.role in LIVE_ROLES
    return False


DRUM_SOURCES = ["Auto-detect", "Raw (multitrack)", "Already processed"]
DRUM_ROLES = ("kick", "snare", "toms", "overheads", "hats", "room", "drums")
SEND_AUTO = ["Off", "Gentle", "Normal", "Strong"]
from .color import COLOR, COLOR_WHEN  # noqa: E402
AUTOMATION = ["Off", "Gentle", "Normal", "Strong"]

DEFAULTS = dict(style="Country", dynamics="Balanced", feel="Steady", vocal="Upfront",
                panning="Natural stage", space="Room", delay="Rhythmic", reverb_a="As in the song", reverb_b="As in the song", reverb_blend="As in the song", mix_style="Auto (from style)", bpm=None,
                match=100, automation="Normal", auto_rides=True, auto_fills=True, auto_sections=True,
                normalize="Off", master="Off (leave it for mastering)", drums="Auto-detect", tracked_comp="Raw",
                eq_amount=100, comp_amount=100,
                main_comp=True, main_eq=True, main_width=True, color="Normal", color_when="Follow the energy", send_auto="Off", send_space=True, send_throws=True, throw_where="At most every 4 bars", throw_db=6,
                throw_leads=False,
                send_swells=True, balance_check="Report", vocal_check="Report", approach="Standard",
                kick_duck="Pro EQ (low end only)", mask_dips="Medium",
                translation="Report", support="Normal", vca="By family", drum_repair="Off",
                main_multiband="Smooth", vocal_chain="Both (Vocal Strip bypassed)",
                phrase_level="Off", phrase_tracks="Vocals")

from .drumrepair import REPAIR_CHOICES as DRUM_REPAIR  # noqa: E402
from .multiband import STRENGTHS as MULTIBAND  # noqa: E402
from .vocalstrip import CHAINS as VOCAL_CHAINS  # noqa: E402
APPROACHES = ["Standard", "Mono first"]
# the kick-to-bass duck: a Pro EQ band dips only the bass's low end on each kick (a rhythmic, pumping feel some
# songs want), or the 2:1 Compressor ducks the whole bass very lightly (smoother), or none
KICK_DUCK = ["Pro EQ (low end only)", "Compressor (whole bass)", "Off"]
# masking dips: every dynamic EQ dip keyed from the lead vocal or a protected part (the dips for parts that clash
# now and then, the leftover-masking dips after the static EQ) and the pads' duck under the vocal.
# (scale on the planned depth, deepest dip, leftover dip range, static cut + dip at one spot)
MASK_DIPS = ["None", "Mild", "Medium", "Aggressive"]
# Supporting parts: how far the band and beds sit under the core. Normal = the textbook placements; Present and
# Forward keep supporting parts audible on speakers and in a car (headphones forgive everything)
SUPPORT = ["Tucked", "Normal", "Present", "Forward"]
SUPPORT_SHIFT = {"Tucked": -1.5, "Normal": 0.0, "Present": 1.5, "Forward": 3.0}
CORE_ROLES = ("lead_vocal", "kick", "snare", "bass", "drums", "toms", "hats")
MASK_DIP_SET = {"Mild": (0.6, 2.0, (1.0, 1.5), 3.0), "Medium": (0.8, 3.0, (1.0, 2.0), 4.0),
                "Aggressive": (1.0, 5.0, (1.5, 3.0), 5.0)}

CHECKS = ["Report", "Report + gentle fixes", "Off"]

MASTER = ["Off (leave it for mastering)", "Pre-master for a mastering engineer (-18 LUFS, peaks -6 dBTP, no limiter)", "-14 LUFS (Spotify, YouTube, Amazon)", "-16 LUFS (Apple Music)",
          "-11 LUFS (loud)", "Match the reference track"]


PREMASTER_LUFS, PREMASTER_PEAK = -18.0, -6.0
# where the faders put the summed mix (LUFS, before the Main chain), by Dynamics: more dynamic = more headroom
MIX_LEVEL = {"Light": -22.0, "Natural": -21.0, "Balanced": -20.0, "Controlled": -19.0, "Punchy": -19.0}      # Waves' pre-master guide: -23..-18 LUFS, peaks -6..-3 dBTP


def is_premaster(choice):
    return bool(choice) and str(choice).startswith("Pre-master")


def master_target(choice, ref=None):
    """LUFS target of a Master choice, or None when off."""
    if not choice or choice.startswith("Off"):
        return None
    if choice.startswith("Pre-master"):
        return PREMASTER_LUFS
    if choice.startswith("Match"):
        return max(-20.0, min(-7.0, float(ref["lufs"]))) if ref else -14.0
    try:
        return float(choice.split()[0])
    except ValueError:
        return None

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


PRIORITY_CHOICES = ["Front", "Normal", "Back"]
_PRIO_OFF = {"Front": 20, "Normal": 0, "Back": -20}
_LEVEL_OFF = {"Front": 3.0, "Normal": 0.0, "Back": -3.0}
_VERB_OFF = {"Front": -2, "Normal": 0, "Back": 3}


_PLACE_DEPTH = {"Front": 1.0, "Normal": 0.0, "Back": -1.0}


def depth(t):
    """Front/back placement from the track list: +1 = all the way front, 0 = nominal, -1 = all the way back."""
    ov = getattr(t, "override", {}) or {}
    d = ov.get("depth")
    if d is None:
        d = _PLACE_DEPTH.get(ov.get("priority") or "Normal", 0.0)
    return max(-1.0, min(1.0, float(d)))


def protected(t):
    """Ticked 'Protect' in the track list: a must-have for clarity and focus. The automatic rules never cut it,
    turn it down or tuck it under anything; in a frequency clash the other part makes room."""
    ov = getattr(t, "override", {}) or {}
    return bool(ov.get("protect", t.role == "lead_vocal"))


def light(t):
    """Already-processed drums (a printed drum mix, or close mics that arrive compressed/limited): touch lightly."""
    return bool(getattr(t, "light", False))


def _mark_processed(tracks, st):
    mode = st.get("drums", "Auto-detect")
    from .drumrepair import drum_style
    ds = drum_style(st)
    for t in tracks:
        t.light, t.light_why = False, ""
        t.repair = ds if (ds and t.role == "drums") else None
        if t.repair or t.role not in DRUM_ROLES or mode.startswith("Raw"):
            continue
        if mode.startswith("Already"):
            t.light, t.light_why = True, "Drum tracks set to Already processed"
        elif t.role == "drums":
            t.light, t.light_why = True, "A stereo drum mix is usually printed with its processing"
        elif t.m["crest_db"] < 12 and t.m["peak_db"] > -3:
            t.light, t.light_why = True, (f"Already compressed/limited: peaks {t.m['peak_db']:.1f} dBFS, only "
                                          f"{t.m['crest_db']:.1f} dB above its average")


def prio_label(t):
    d = depth(t)
    return "Front" if d >= 0.5 else "Back" if d <= -0.5 else "Normal"


def prio(t):
    return t.info["priority"] + 20 * depth(t)


BRIGHT_ROLES = ("acoustic", "mandolin", "banjo", "dobro")


def bright_excess(t):
    """How much brighter than a studio-ready acoustic this part is, in dB (0 = not bright). Acoustic instruments
    recorded close or with bright mics/preamps carry a lot of 5-18 kHz: compared with the top of their own
    spectrum (presence 5-9 kHz around -18 dB, air 9-18 kHz around -21 dB of the total in a finished mix)."""
    if t.role not in BRIGHT_ROLES:
        return 0.0
    z = t.zones
    return max(0.0, z["presence"] + 18.0, z["air"] + 21.0)


def _depth_tone(recs, tracks):
    """Soundstage: parts up front a little brighter, parts in back a little warmer (more reverb is in _sends)."""
    for r, t in zip(recs, tracks):
        d = depth(t)
        if abs(d) < 0.25 or t.role in ("kick", "bass") or light(t):
            continue
        if d > 0:
            if bright_excess(t) >= 1.0:
                continue                          # bright already: up front without more top
            g, f, why = round(1.5 * d, 1), 10000, "Up front: a little brighter and closer"
        else:
            g, f, why = round(2.0 * d, 1), 8000, "In the back: softer top so it sits behind the front parts"
        for c in r["eq_candidates"]:
            if c.get("shelf") and c["freq"] >= 5000:
                c["gain"] = round(max(-6.0, min(4.5, c["gain"] + g)), 1)
                c["why"] += "; " + why
                break
        else:
            r["eq_candidates"].append(dict(freq=f, gain=g, q=0.7, shelf=True, prio=44, why=why))


def _pow_sum(dbs):
    dbs = [d for d in dbs if d is not None]
    return 10 * math.log10(sum(10 ** (d / 10) for d in dbs)) if dbs else -120.0


# ------------------------------------------------------------------ global
def build_fx_channels(st, bpm):
    """Always the same four FX channels: Reverb A, Reverb B, Delay A, Delay B."""
    space = st["space"]
    decay = {"Dry": 0.6, "Intimate": 0.9, "Room": 1.3, "Spacious": 1.9, "Big": 2.7}[space]
    if st["style"] in ("Praise & Worship", "Ballad"):
        decay *= 1.2
    pre = clamp(note_ms(bpm, 1 / 16) / 4, 10, 45) if bpm else 25
    q = f" = {note_ms(bpm, 1):.0f} ms" if bpm else ""
    dq = f" = {note_ms(bpm, 0.75):.0f} ms" if bpm else ""
    d = st["delay"]
    fb = {"Minimal": 15, "Slapback": 18, "Rhythmic": 25, "Ambient": 40}[d]
    def size(dec):
        return round(clamp(dec / 3.0, 0.1, 0.9), 3)
    fx = [
        dict(name="Reverb A", use="vocal plate", plugin="Mixverb (or Room Reverb / Open Air plate)",
             settings=f"Decay ~{decay * 0.85:.1f} s (Mixverb size {size(decay * 0.85) * 100:.0f}%, damping 20%), "
                      f"pre-delay {pre:.0f} ms, 100% wet",
             params=dict(kind="reverb", predelay=pre / 1000, size=size(decay * 0.85), damp=0.2, decay=decay * 0.85)),
        dict(name="Reverb B", use="room/hall", plugin="Mixverb (or Room Reverb)",
             settings=f"Decay ~{decay:.1f} s (Mixverb size {size(decay) * 100:.0f}%, damping 35%), "
                      f"pre-delay {pre * 0.6:.0f} ms, 100% wet",
             params=dict(kind="reverb", predelay=pre * 0.6 / 1000, size=size(decay), damp=0.35, decay=decay)),
    ]
    slap_beats = round(max(0.110 * bpm / 60.0, 0.0625), 4) if bpm else 0.1875
    if d == "Slapback":
        fx.append(dict(name="Delay A", use="slapback", plugin="Beat Delay (or Analog Delay)",
                       settings="Time ~110 ms (90-130 to taste), feedback 8%, low cut 300 Hz, high cut 4 kHz, 100% wet",
                       params=dict(kind="delay", beats=slap_beats, feedback=8, locut=300, hicut=4000)))
        fx.append(dict(name="Delay B", use="1/4 note", plugin="Beat Delay (or Analog Delay, tempo sync)",
                       settings=f"1/4 note{q}, feedback {fb}%, low cut 250 Hz, high cut 5 kHz, 100% wet",
                       params=dict(kind="delay", beats=1.0, feedback=fb, locut=250, hicut=5000)))
    else:
        fx.append(dict(name="Delay A", use="1/4 note", plugin="Beat Delay (or Analog Delay, tempo sync)",
                       settings=f"1/4 note{q}, feedback {fb}%, low cut 250 Hz, high cut 5 kHz, 100% wet",
                       params=dict(kind="delay", beats=1.0, feedback=fb, locut=250, hicut=5000)))
        fx.append(dict(name="Delay B", use="dotted 1/8", plugin="Beat Delay (or Analog Delay, tempo sync)",
                       settings=f"Dotted 1/8{dq}, feedback {max(fb - 5, 10)}%, low cut 300 Hz, high cut 4.5 kHz, "
                                f"100% wet; try it into Reverb B",
                       params=dict(kind="delay", beats=0.75, feedback=max(fb - 5, 10), locut=300, hicut=4500)))
    vibe = VIBES.get(st.get("mix_style"))
    if vibe:      # the era's ambience replaces the generic reverbs and delays (Space still sets how much is sent)
        def rv(name, spec, scale):
            use, sz, damp, pre_ms = spec
            sz = round(clamp(sz * scale, 0.1, 0.95), 3)
            return dict(name=name, use=use, plugin="Mixverb (or Room Reverb)",
                        settings=f"{use}: Mixverb size {sz * 100:.0f}%, damping {damp * 100:.0f}%, "
                                 f"pre-delay {pre_ms:.0f} ms, 100% wet",
                        params=dict(kind="reverb", predelay=pre_ms / 1000, size=sz, damp=damp, decay=sz * 3.0),
                        spec=spec)

        def dl(name, spec):
            use, t, fbk, lo, hi = spec
            if isinstance(t, str):                       # a time in ms (tape slap): into beats at this tempo
                ms = float(t[:-2])
                beats = round(ms / 1000 * (bpm or 120) / 60.0, 4)
                txt = f"~{ms:.0f} ms"
            else:
                beats = t
                txt = (f"{'dotted 1/8' if t == 0.75 else '1/4 note' if t == 1.0 else f'{t} beats'}"
                       + (f" = {note_ms(bpm, t):.0f} ms" if bpm else ""))
            return dict(name=name, use=use, plugin="Beat Delay (tempo sync)",
                        settings=f"{use}: {txt}, feedback {fbk}%, low cut {lo} Hz, high cut {hi / 1000:g} kHz, 100% wet",
                        params=dict(kind="delay", beats=beats, feedback=fbk, locut=lo, hicut=hi))
        # Space nudges the reverb sizes a little around the era's sound
        scale = {"Dry": 0.8, "Intimate": 0.9, "Room": 1.0, "Spacious": 1.1, "Big": 1.2}[space]
        fx = [rv("Reverb A", vibe["reverb_a"], scale), rv("Reverb B", vibe["reverb_b"], scale),
              dl("Delay A", vibe["delay_a"]), dl("Delay B", vibe["delay_b"])]
    # optional: a dedicated echo for the vocal's delay throws, used only if the song has an FX channel named Throw
    fx.append(dict(name="Throw", use="vocal delay throws", plugin="Beat Delay (tempo sync)", optional=True,
                   settings=f"Optional - add it to your template for a dedicated echo on the vocal's delay throws. "
                            f"1/4 note{q}, feedback 35% (about four repeats), low cut 400 Hz, high cut 4.5 kHz, "
                            f"100% wet; route its output to Reverb B for echoes that bloom. Its send stays off except "
                            f"on the throws.",
                   params=dict(kind="delay", beats=1.0, feedback=35, locut=400, hicut=4500)))
    # optional: a short, nearly invisible room that puts parts recorded one at a time in the same space
    # (Mike Senior's "blend" reverb). Used only if the song has an FX channel named Blend.
    for f_ in fx:
        if f_["name"] == "Reverb A":
            f_["play"] = st.get("reverb_a", "As in the song")
        elif f_["name"] == "Reverb B":
            f_["play"] = st.get("reverb_b", "As in the song")
            f_["room"] = room_for(st, f_.get("spec") if vibe else None)
    fx.append(dict(name="Blend", use="short blend room", plugin="Mixverb", optional=True,
                   settings="Optional - add it to your template. A very short room (Mixverb size 12%, damping 50%, "
                            "no pre-delay, 100% wet, about 0.3-0.4 s). It shouldn't be heard as reverb: it glues "
                            "parts recorded separately into one space. Sent from the band and backing vocals, "
                            "not the kick, bass or lead vocal.",
                   params=dict(kind="reverb", predelay=0.0, size=0.12, damp=0.5, decay=0.36),
                   play=st.get("reverb_blend", "As in the song"), room=dict(BLEND_ROOM)))
    if st.get("color", "Normal") != "Off" or st.get("_color_picked"):
        from .color import fx_channels
        fx += fx_channels()
    return fx


# ------------------------------------------------------------------ per track
def _hpf(t):
    """Kick and bass own the low end; everything else gets as much low cut as its character allows."""
    lo, hi = t.info["hpf"]
    if t.role in ("bass", "kick", "drums"):
        f = clamp(t.m["low_3pct_hz"] * 0.7, lo, hi)
        if t.m["fundamental_hz"] > 0:
            f = min(f, t.m["fundamental_hz"] * 0.7)
    else:
        f = clamp(t.m["low_3pct_hz"] * 0.9, lo, hi)
        if t.m["fundamental_hz"] > 0 and t.info["family"] != "drums" or t.role == "toms":
            # never cut into the lowest note: keeps the instrument's character
            f = min(f, max(t.m["fundamental_hz"] * 0.8, 60 if t.role != "toms" else 40))
    return round(max(f, 20) / 5) * 5


def _comp1(t, st, bpm):
    dyn = st["dynamics"]
    spread = t.m["spread"]
    # compress for a reason (Senior): only when the level actually moves around. Lead vocal and bass are the
    # exceptions - they have to hold steady against the whole band.
    need = {"Light": 7.5, "Natural": 6.0, "Balanced": 5.0, "Controlled": 3.0, "Punchy": 5.0}[dyn]
    always = t.role in ("lead_vocal", "bass")
    if spread < need and not always:
        return None
    gr = {"Light": 1.5, "Natural": 2.0, "Balanced": 3.0, "Controlled": 5.0, "Punchy": 4.0}[dyn]
    if not always:
        gr = min(gr, 1.0 + 0.5 * (spread - need))     # barely uneven -> barely compressed
    gr *= st.get("comp_amount", 100) / 100.0
    if gr < 0.5:
        return None
    if t.role in ("room", "overheads", "hats"):
        gr *= 0.6
    ratio = 2.0 if spread < 6 else 3.0 if spread < 10 else 4.0 if spread < 15 else 5.0
    ratio += {"Light": -1.0, "Natural": -0.5, "Balanced": 0, "Controlled": 1.0, "Punchy": 0.5}[dyn]
    ratio = clamp(ratio, 1.5, 5)          # Moulton: 5:1 is about the most a compressor should do
    squeezed = pre_squeezed(t, st)
    if squeezed:        # already squeezed at tracking: gentle leveling only, slower attack keeps what's left of the attack
        # a touch more when it still moves around a lot (light tracking compression didn't catch it all)
        extra = clamp((spread - need - 3.0) / 3.0, 0.0, 1.0) * 0.5
        gr = min(gr, (1.5 if t.role == "lead_vocal" else 1.0) + extra)
        ratio = min(ratio, 2.0)
    ref = t.m["level_p90"]
    if t.info["family"] == "drums":
        ratio = {"Light": 2.5, "Natural": 3.0, "Balanced": 4.0, "Controlled": 4.0, "Punchy": 4.0}[dyn]
        ref = t.m["level_p98"]
    thr = ref - gr / (1 - 1 / ratio)
    thr = clamp(thr, -50, -2)
    att = {"lead_vocal": 8, "bgv": 12, "bass": 25, "kick": 25, "snare": 15, "toms": 20, "drums": 25,
           "acoustic": 18, "mandolin": 15, "banjo": 15, "electric": 15, "lead_guitar": 15, "piano": 20,
           "pad": 30, "organ": 30, "strings": 30, "choir": 25}.get(t.role, 20)
    if dyn in ("Punchy", "Light") or squeezed:
        att *= 1.5
    if t.info.get("dark"):                # rubber bridge: little sustain to even out - keep the pluck
        att = max(att, 25)
        ratio = min(ratio, 2.5)
        thr = clamp(ref - gr / (1 - 1 / ratio), -50, -2)
    if bpm:
        rel = note_ms(bpm, 0.5 if st["feel"] != "Laid-back" else 1.0)
        if st["feel"] == "Driving":
            rel *= 0.75
    else:
        rel = {"Laid-back": 250, "Steady": 160, "Driving": 110}[st["feel"]]
    if t.role in ("pad", "organ", "strings", "choir"):
        rel *= 1.6
    rel = clamp(rel, 50, 800)             # Moulton: attack and release both under 50 ms modulate the audio
    return dict(threshold=round(thr, 1), ratio=round(ratio, 1), attack=round(att / 1000, 4),
                release=round(rel / 1000, 3), gain=round(gr * 0.5, 1), gr=gr, squeezed=squeezed)


def _comp2_text(t, st, bpm):
    dyn = st["dynamics"]
    wants = {
        "Light": (),
        "Natural": ("lead_vocal",),
        "Balanced": ("lead_vocal", "bass"),
        "Controlled": ("lead_vocal", "bgv", "bass", "acoustic", "electric", "piano", "mandolin", "banjo", "steel",
                       "dobro", "fiddle", "snare", "kick", "drums"),
        "Punchy": ("lead_vocal", "bass", "kick", "snare", "drums"),
    }[dyn]
    if t.role not in wants or pre_squeezed(t, st) or st.get("comp_amount", 100) <= 50:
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
    r = dict(name=t.name, file=t.path, timeline=getattr(t, "timeline", None), role=t.role, role_label=t.info["label"], bus=t.info["bus"],
             stereo=bool(t.is_stereo), measures={k: round(v, 2) for k, v in t.m.items()},
             zones={k: round(v, 1) for k, v in t.zones.items()}, stages=[], notes=[], dynamic_eq=[],
             eq_candidates=[], fat={})
    # HPF
    hpf = _hpf(t)
    if light(t):
        hpf = min(hpf, 30) if t.role in ("kick", "drums", "toms") else min(hpf, 80)
    r["fat"]["hpf"] = hpf
    r["stages"].append(dict(stage="HPF", plugin="Fat Channel HPF",
                            setting=f"{hpf} Hz",
                            why=(f"Lowest useful content starts near {fmt_hz(t.m['low_3pct_hz'])}" if t.m['low_3pct_hz'] >= 20
                                 else "Content (or rumble) right down to the bottom - the low end of this role's range")
                                + (f"; fundamental around {fmt_hz(t.m['fundamental_hz'])}" if t.role in ("bass", "kick") else "")))
    if getattr(t, "repair", None):
        from . import drumrepair
        spec = drumrepair.DRUM_STYLES[t.repair]
        r["fat"]["hpf"] = spec["hpf"]
        r["stages"][-1]["setting"] = f"{spec['hpf']} Hz"
        r["_repair_comp"] = drumrepair.plan(t, r, t.repair, bpm, note_ms, clamp, fmt_hz)
        r["notes"].append(f"Drum mix repair: {t.repair} drum-bus target - small moves toward a finished kit; "
                          f"adjust by ear")
        return r
    if light(t):
        r["light"] = t.light_why
        r["stages"].append(dict(stage="Comp 1", plugin="-", setting="Off",
                                why=f"Already processed - light touch: level, pan and sends only ({t.light_why})"))
        r["notes"].append(f"Light touch: {t.light_why}. No gate, compression or corrective EQ.")
        return r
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
                                why=(f"Recorded through a compressor already: light leveling only, ~{c1['gr']:.0f} dB on peaks, 2:1, "
                                     f"slow attack" if c1.get("squeezed") else
                                     f"Level spread {t.m['spread']:.1f} dB in active parts; aiming ~{c1['gr']:.0f} dB on peaks")))
    else:
        r["stages"].append(dict(stage="Comp 1", plugin="-", setting="Off",
                                why=f"Level already even (spread {t.m['spread']:.1f} dB) - no reason to compress it"))
    # EQ candidates (corrective + tone); conflicts added later
    z = t.zones
    if t.role not in ("bass", "kick", "drums", "toms") and z["lowmid"] > z["mid"] + 4:
        amt = -clamp((z["lowmid"] - z["mid"] - 4) * 0.6 + 2, 2, 5)
        if t.info.get("dark"):          # rubber bridge: the low-mid thump is the instrument - a light clean-up only
            amt = max(amt, -2.0)
        r["eq_candidates"].append(dict(freq=300, gain=round(amt, 1), q=0.9, prio=70,
                                       why=f"Low-mid build-up ({z['lowmid']:.0f} vs mid {z['mid']:.0f} dB re total): mud"
                                           + ("; kept light - the thump is the sound" if t.info.get("dark") else "")))
    if t.role == "kick" and z["lowmid"] > z["low"] - 6:
        r["eq_candidates"].append(dict(freq=380, gain=-3, q=1.4, prio=65, why="Boxy kick resonance region"))
    tonal = t.role in ("lead_vocal", "bgv", "bass", "steel", "lead_guitar", "fiddle", "harmonica", "choir", "strings", "pad", "organ")
    static_n = 0
    drums = t.info["family"] == "drums"
    for res in ([] if drums else t.resonances):   # drum rings are part of the sound: leave them
        if res["excess_db"] < 6:
            continue
        need = 0.8 if tonal else 0.5
        if t.role == "lead_vocal" and 2500 <= res["freq"] <= 5000 and res["steady"] >= need:
            # a fixed cut here dulls the vocal under guitars and cymbals: dip it only when it gets loud
            r["dynamic_eq"].insert(0, dict(freq=res["freq"], range_db=-round(clamp(res["excess_db"] * 0.3, 2, 4), 1),
                                           q=3.0, key="self", why=f"Vocal resonance at {fmt_hz(res['freq'])} "
                                           f"(+{res['excess_db']:.1f} dB) - dips only on loud notes, so the vocal "
                                           f"keeps its brightness"))
            continue
        if t.info.get("dark") and 150 <= res["freq"] <= 500:
            continue                    # rubber bridge: its 150-500 Hz body peak is the thump, not a ring
        if res["steady"] >= need and static_n < 2:
            static_n += 1
            r["eq_candidates"].append(dict(freq=res["freq"], gain=-round(clamp(res["excess_db"] * 0.3, 2, 4), 1), q=4.0,
                                           prio=80, why=f"Steady ringing peak at {fmt_hz(res['freq'])} "
                                                        f"(+{res['excess_db']:.1f} dB over neighbors)"))
        elif not r["dynamic_eq"] and res["peak_excess_db"] >= 9 and res["steady"] < 0.35:
            r["dynamic_eq"].append(dict(freq=res["freq"], range_db=-round(clamp(res["peak_excess_db"] * 0.5, 2, 6), 1), q=4.0,
                                        key="self", why=f"Ring at {fmt_hz(res['freq'])} that comes and goes"))
    # lead vocal harshness on loud notes: a 2.5-5 kHz band that grows faster than the mids as the singer pushes
    # (fatiguing at volume, fine when soft) -> a dynamic band that only dips on the loud notes
    if t.role == "lead_vocal" and not any(2500 <= d["freq"] <= 5000 for d in r["dynamic_eq"]):
        from .analysis import BAND_CENTERS
        act = t.frame_active[:t.band_db.shape[1]]
        if act.sum() > 50:
            bd = t.band_db[:, act]
            tot = 10 * np.log10((10 ** (bd / 10)).sum(axis=0) + 1e-20)
            refb = (BAND_CENTERS >= 700) & (BAND_CENTERS < 1800)
            refl = 10 * np.log10((10 ** (bd[refb] / 10)).sum(axis=0) + 1e-20)
            loud = tot >= np.percentile(tot, 90)
            mid = (tot >= np.percentile(tot, 40)) & (tot <= np.percentile(tot, 60))
            best = None
            for i in np.where((BAND_CENTERS >= 2500) & (BAND_CENTERS <= 5000))[0]:
                g = float(np.median(bd[i, loud] - refl[loud]) - np.median(bd[i, mid] - refl[mid]))
                if g >= 3.0 and (best is None or g > best[1]):
                    best = (float(BAND_CENTERS[i]), g)
            if best:
                r["dynamic_eq"].insert(0, dict(freq=round(best[0]), range_db=-round(clamp(best[1] * 0.8, 2, 4), 1),
                                               q=2.5, key="self",
                                               why=f"Harsh on loud notes around {fmt_hz(best[0])} (+{best[1]:.1f} dB "
                                                   f"against the mids when pushed) - dips only when it gets loud"))
    # cymbal harshness: a 2.5-8 kHz band that flares on hard hits -> dynamic EQ (only dips on the loud ones)
    if t.role in ("overheads", "hats", "room", "percussion"):
        from .analysis import BAND_CENTERS
        sel = np.where((BAND_CENTERS >= 2500) & (BAND_CENTERS <= 8000))[0]
        act = t.frame_active[:t.band_db.shape[1]]
        if act.any() and len(sel):
            bd = t.band_db[:, act]
            spread = np.percentile(bd[sel], 97, axis=1) - np.percentile(bd[sel], 50, axis=1)
            # compare with the band's neighbours so a generally bright track isn't flagged
            ref = np.percentile(bd[(BAND_CENTERS >= 800) & (BAND_CENTERS < 2000)].sum(axis=0), 97) \
                - np.percentile(bd[(BAND_CENTERS >= 800) & (BAND_CENTERS < 2000)].sum(axis=0), 50)
            k = int(np.argmax(spread))
            harsh = float(spread[k] - max(ref, 0) * 0.5)
            if harsh > 6 or t.role in ("overheads", "hats"):
                if t.role in ("overheads", "hats") and harsh <= 6:
                    k = int(np.argmax(np.percentile(bd[sel], 97, axis=1)))   # loudest cymbal band on hits
                    harsh = 7.5
                fc = float(BAND_CENTERS[sel[k]])
                r["dynamic_eq"].insert(0, dict(freq=round(fc), range_db=-round(clamp(harsh * 0.4, 3, 6), 1), q=2.0,
                                               key="self", why=f"Cymbal harshness at {fmt_hz(fc)} flares on hard hits"))
    # tone shaping by role/style/settings
    vf = st["vocal"]
    if t.role == "lead_vocal":
        need = 2.5 if vf == "Upfront" else 1.5 if vf == "Balanced" else 0.0
        if need and z["uppermid"] < z["mid"] - 3:
            r["eq_candidates"].append(dict(freq=3500, gain=need, q=0.8, prio=55, why="Presence for intelligibility"))
        if st["style"] in ("Folk", "Country", "Americana", "Praise & Worship", "Pop", "Ballad") and z["air"] < -28:
            r["eq_candidates"].append(dict(freq=10000, gain=1.5, q=0.7, shelf=True, prio=40, why="A little air"))
    if t.role == "acoustic" and not t.info.get("dark") and st["style"] in ("Folk", "Country", "Americana", "Praise & Worship", "Ballad") and z["air"] < -26:
        r["eq_candidates"].append(dict(freq=10000, gain=1.5, q=0.7, shelf=True, prio=40, why="Sparkle on strums"))
    if t.role == "bass" and z["mid"] < -20:
        # narrow and a little higher, so the lift doesn't spill back into the 300-600 Hz mud zone
        r["eq_candidates"].append(dict(freq=1000, gain=2.0, q=1.6, prio=45,
                                       why="Bass definition so it reads on small speakers"))
    if t.role == "bass":
        r["eq_candidates"].append(dict(freq=250, gain=-2.0, q=1.0, prio=52,
                                       why="Clear the low-mid mud zone (250 Hz) so guitars, keys and vocals have room"))
    if t.role == "kick":
        r["eq_candidates"].append(dict(freq=400, gain=-3.0, q=1.4, prio=52,
                                       why="Take out the boxy 'cardboard' zone (300-500 Hz); thump below, beater above"))
    bx = bright_excess(t)
    if bx >= 1.0:
        # bright as recorded (close mic, bright mic or preamp): ease the top so it sits like a finished acoustic
        r["eq_candidates"].append(dict(freq=8000, gain=-round(clamp(bx * 0.7 + 1.0, 1.5, 4.0), 1), q=0.7, shelf=True,
                                       prio=58, kind="sound",
                                       why=f"Bright as recorded ({bx:.0f} dB more top than a finished acoustic): "
                                           f"softer shelf above 8 kHz"))
        r["_bright"] = True
    if t.role in ("mandolin", "banjo", "acoustic", "dobro") and z["uppermid"] > z["mid"] + 4 and not r["dynamic_eq"]:
        r["dynamic_eq"].append(dict(freq=3000, range_db=-3.0, q=1.2, key="self",
                                    why="Pick harshness in 2-5 kHz rises above the mids on hard strums"))
    if t.role == "harmonica":
        # reeds pile up in 2-5 kHz and get shrill when played hard: a static dip where it's harshest, a dynamic
        # one on the loud notes and a little less fizz on top
        from .analysis import BAND_CENTERS
        sel = np.where((BAND_CENTERS >= 2000) & (BAND_CENTERS <= 5000))[0]
        ref = np.where((BAND_CENTERS >= 800) & (BAND_CENTERS < 2000))[0]
        act = t.frame_active[:t.band_db.shape[1]]
        fc, excess = 3150.0, 0.0
        if act.any() and len(sel):
            bd = t.band_db[:, act]
            med = np.median(bd, axis=1)
            k = int(np.argmax(med[sel]))
            fc = float(BAND_CENTERS[sel[k]])
            excess = float(med[sel[k]] - np.mean(med[ref]))
        r["eq_candidates"].append(dict(freq=round(fc), gain=-round(clamp(2.5 + excess * 0.3, 2.5, 5.0), 1), q=1.4,
                                       prio=70, why=f"Harmonica harshness around {fmt_hz(fc)}"))
        r["dynamic_eq"].insert(0, dict(freq=round(fc), range_db=-4.0, q=1.6, key="self",
                                       why="Tames the shrill loud notes (dips only when it's played hard)"))
        r["eq_candidates"].append(dict(freq=9000, gain=-2.0, q=0.7, shelf=True, prio=45, why="Less reed fizz on top"))
    if t.role in ("electric", "lead_guitar") and z["uppermid"] > z["mid"] + 1:
        r["eq_candidates"].append(dict(freq=3200, gain=-2.0, q=1.2, prio=50, why="Fizz/harsh upper mids"))
    for c in r["eq_candidates"]:
        c.setdefault("kind", "sound")      # shaping this part's own sound (vs fitting it to the others)
    return r


def _throttle_eq(tracks, recs, st):
    """EQ amount scales the sound-shaping and clash moves (the tone-balance moves follow Match the target).
    Pre-processed parts: sound-shaping moves at half strength - cuts for mud, harshness or boom, and only a touch
    of lift (at most +1.5 dB) for a part that is still thin or dull; their preset, outboard EQ or mic choice already
    set most of that tone. Locked moves (mono, timing) are left alone."""
    amt = st.get("eq_amount", 100) / 100.0
    for r, t in zip(recs, tracks):
        pre = pre_squeezed(t, st)
        r["_bal_scale"] = amt * (0.5 if pre else 1.0)
        keep = []
        for c in r["eq_candidates"]:
            if c.get("locked"):
                keep.append(c)
                continue
            g = c["gain"] * amt
            if pre and c.get("kind") == "sound":
                g = min(g * 0.5, 1.5)                 # tidy, don't reshape: half strength, lifts at most +1.5 dB
            if abs(g) < 0.5:
                continue
            keep.append(dict(c, gain=round(g, 1)))
        r["eq_candidates"] = keep
        dyn = []
        for d in r.get("dynamic_eq", []):
            rg = d["range_db"] if d.get("kick_duck") else d["range_db"] * amt * (0.5 if pre and d.get("key") == "self" else 1.0)
            if abs(rg) >= 1.0:
                dyn.append(dict(d, range_db=round(rg, 1)))
        r["dynamic_eq"] = dyn


def _octave(f):
    return int(math.floor(math.log2(max(f, 20) / 22.0)))       # ~22-44, 44-88 ... 5.6-11k, 11-22k


TRANSIENT_ROLES = ("snare", "toms", "hats", "shaker", "tambourine", "percussion", "kick")


def spectral_manage(recs, tracks):
    """Dave Moulton's spectral management: rank the parts, let the most important claim the octaves it boosts,
    and move a lower part's boost to the next octave over instead of boosting in the same place. A short,
    percussive part and a sustained part can share an octave without masking, so they don't move. Kick/bass
    pairing moves, shelves and locked balance moves are left alone."""
    order = sorted(range(len(recs)), key=lambda i: -prio(tracks[i]))
    claims = {}                                    # octave -> (prio, transient?)
    for i in order:
        t, r = tracks[i], recs[i]
        tr = t.role in TRANSIENT_ROLES or t.info["family"] == "drums"
        for c in r.get("eq_candidates", []):
            if c["gain"] < 1.0 or c.get("shelf") or c.get("locked") or not (250 <= c["freq"] <= 11000):
                continue
            o = _octave(c["freq"])
            held = claims.get(o)
            if held and held[1] == tr and held[0] > prio(t) and c.get("moved") is None:
                for step in ((1, -1) if c["freq"] >= 2000 else (-1, 1)):
                    if o + step not in claims and 250 <= c["freq"] * 2 ** step <= 11000:
                        c["why"] = (c.get("why", "") + f" (moved from {fmt_hz(c['freq'])}: a more important part "
                                    f"boosts there)").strip()
                        c["freq"] = round(c["freq"] * 2 ** step)
                        c["moved"] = step
                        o += step
                        break
                else:
                    c["gain"] = round(c["gain"] * 0.5, 1)
                    c["why"] = c.get("why", "") + " (halved: the octaves around it belong to more important parts)"
            claims.setdefault(o, (prio(t), tr))


def _nudge(recs, automation, name, db, note=None):
    for r in recs:
        if r["name"] == name and not r.get("skip"):
            r["fader_db"] = round(r["fader_db"] + db, 1)
            ln = (automation or {}).get("lanes", {}).get(name) if isinstance(automation, dict) else None
            if ln:
                ln["fader_db"] = r["fader_db"]
            r["notes"].append(note or f"Self-check: fader {db:+.1f} dB (gentle fix)")
            return True
    return False


def _bgv_place(tracks, recs, automation):
    """Primary backing vocals: clear, but placed under the lead - about 3 dB under it at the nominal place, 6 dB
    when placed Back (1.5 dB at Front); a little more when there are many parts. Set last, on the balance as it
    finally stands, so no earlier rule (Primary never being turned down, the car-test lifts) leaves them too hot."""
    leads = [(r, t) for r, t in zip(recs, tracks) if t.role == "lead_vocal" and not r.get("skip")]
    if not leads:
        return

    def level(r, t):
        c = (r.get("fat") or {}).get("comp") or {}
        return t.m["lufs"] + r["fader_db"] + 0.5 * c.get("gain", 0.0)
    lead = max(level(r, t) for r, t in leads)
    bg = [(r, t) for r, t in zip(recs, tracks) if t.role in ("bgv", "choir") and protected(t) and not r.get("skip")]
    extra = 10 * math.log10(len(bg) / 4) if len(bg) > 4 else 0.0
    for r, t in bg:
        d = depth(t)
        gap = 3.0 + 3.0 * max(0.0, -d) - 1.5 * max(0.0, d) + extra
        move = round((lead - gap) - level(r, t), 1)
        if abs(move) >= 0.3:
            _nudge(recs, automation, t.name, move,
                   f"Primary backing vocal: {move:+.1f} dB to sit {gap:.1f} dB under the lead "
                   f"({prio_label(t)}) - clear, but under it")


AIM_UP, AIM_DOWN = 6.0, 3.0      # most the Vocal setting moves the lead (dB)


def _aim_vocal(tracks, recs, st, automation):
    """The Vocal setting aims the lead at the genre's target: measure where it sits over the band on Mix Prep's model
    and, if it's outside the range for the Style and Vocal setting (Upfront: the top of the range, Blended: the
    bottom), move it to the middle of that range - at most +6 / -3 dB. Backing vocals follow the full move, so the
    harmonies keep their place under the lead. Inside the range nothing moves. Runs after the balance and car-test
    fixes, so it aims the balance that is actually written."""
    from .vocalspace import check as vs_check
    leads = [t for t in tracks if t.role == "lead_vocal"]
    if not leads:
        return None
    try:
        vs = vs_check(tracks, recs, st, automation)
    except Exception:
        return None
    if not vs or not vs.get("metrics") or not vs.get("target"):
        return None
    lo, hi = vs["target"]
    lar = vs["metrics"]["lar"]
    if lo <= lar <= hi:
        return dict(moved=0.0, before=lar, aim=None, target=(lo, hi))
    aim = (lo + hi) / 2
    d = round(max(-AIM_DOWN, min(AIM_UP, aim - lar)), 1)
    if abs(d) < 0.3:
        return dict(moved=0.0, before=lar, aim=aim, target=(lo, hi))
    why = (f"Vocal {st.get('vocal', 'Balanced')}: {d:+.1f} dB to sit {aim:.1f} dB over the band "
           f"({st.get('custom_name') or st.get('style')} target {lo:.1f} to {hi:.1f}; it measured {lar:+.1f})")
    for t in leads:
        _nudge(recs, automation, t.name, d, why)
    for t in tracks:
        if t.role in ("bgv", "choir") or (t.role or "").startswith("bgv"):
            _nudge(recs, automation, t.name, d,
                   f"Vocal {st.get('vocal', 'Balanced')}: {d:+.1f} dB, following the lead")
    return dict(moved=d, before=lar, aim=aim, target=(lo, hi))


def _self_checks(tracks, recs, st, automation):
    """Vocal space and balance checks on Mix Prep's model of the mix; with 'Report + gentle fixes', nudge faders
    by at most 1.5 dB toward what the checks ask for, then measure again so the report shows the result."""
    from .vocalspace import check as vs_check, LAR_TARGET, VOCAL_SHIFT
    from .balancecheck import check as bc_check, fixes as bc_fixes

    def run():
        vs = bc = None
        try:
            if st.get("vocal_check", "Report") != "Off":
                vs = vs_check(tracks, recs, st, automation)
        except Exception as e:                  # a report, never a reason to fail the run
            vs = dict(summary=f"Not measured ({e})", status="note", rows=[], metrics=None)
        try:
            if st.get("balance_check", "Report") != "Off":
                bc = bc_check(tracks, recs, st, automation)
        except Exception as e:
            bc = dict(summary=f"Not measured ({e})", status="note", parts=[], inversions=[])
        return vs, bc
    mono_first = None
    if st.get("approach") == "Mono first":
        from .balancecheck import pan_out
        try:
            mono_first, trims = pan_out(tracks, recs, automation)
            for nm, d in trims.items():
                for r in recs:
                    if r["name"] == nm:
                        r["fader_db"] = round(r["fader_db"] + d, 2)
                        ln = (automation or {}).get("lanes", {}).get(nm) if isinstance(automation, dict) else None
                        if ln:
                            ln["fader_db"] = r["fader_db"]
                        r["notes"].append(f"Mono first: {d:+.2f} dB after panning out (as audible as in the mono "
                                          f"balance, no more)")
        except Exception as e:
            mono_first = dict(rows=[], trims={}, error=str(e))
    st["_mono_first"] = mono_first
    vs, bc = run()
    applied_v, applied_b = {}, {}
    if st.get("balance_check") == "Report + gentle fixes" and bc and bc.get("parts"):
        by = {t.name: t for t in tracks}
        for name, d in bc_fixes(bc).items():
            base = name.split(" (")[0]
            targets = [name] if name in by else [m for m in by if m in name]   # a grouped kick or snare: all its mics
            for nm in targets:
                if by.get(nm) is not None and by[nm].role != "lead_vocal" and not protected(by[nm]):
                    if _nudge(recs, automation, nm, d):
                        applied_b[nm] = d
    tr = None
    if st.get("translation", "Report") != "Off":
        from .balancecheck import translation
        try:
            tr, tfix = translation(tracks, recs, automation, bc=bc)
            if st.get("translation") == "Report + gentle fixes":
                by = {t.name: t for t in tracks}
                applied_t = {}
                for nm, d in tfix.items():
                    if by.get(nm) is not None and _nudge(recs, automation, nm, d):
                        applied_t[nm] = d
                if applied_t:
                    applied_b.update({})
                    tr, _ = translation(tracks, recs, automation, bc=bc)
                    tr["applied"] = applied_t
                    vs, bc = run()
        except Exception as e:
            tr = dict(rows=[], summary=f"Not measured ({e})", status="note")
    st["_translation"] = tr
    # the Vocal aim comes last, on the balance after the fixes, so the fixes can't undo what it set
    st["_vocal_aim"] = _aim_vocal(tracks, recs, st, automation)
    _bgv_place(tracks, recs, automation)
    vs, bc = run()
    if not (st["_vocal_aim"] or {}).get("moved") and st.get("vocal_check") == "Report + gentle fixes" \
            and vs and vs.get("metrics"):
        lo, hi = vs["target"]
        lar = vs["metrics"]["lar"]
        d = (lo - lar) if lar < lo else (hi - lar) if lar > hi else 0.0
        d = round(max(-1.5, min(1.5, d)), 1)
        if abs(d) >= 0.3:
            for t in tracks:
                if t.role == "lead_vocal" and _nudge(recs, automation, t.name, d):
                    applied_v[t.name] = d
    if applied_v or applied_b:
        vs, bc = run()
        if vs and applied_v:
            vs["applied"] = applied_v
        if bc and applied_b:
            bc["applied"] = applied_b
    if vs is not None and st.get("_vocal_aim"):
        vs["aimed"] = st["_vocal_aim"]
    return vs, bc


def _mask_dip_strength(recs, mode):
    """Masking dips knob: scale and cap every dip keyed from the vocal or a protected part (not the kick duck, not
    self-keyed bands like the de-esser); None removes them, and the pads' duck under the vocal with them."""
    for r in recs:
        keep = []
        for d in r.get("dynamic_eq", []):
            if d.get("key") in (None, "self") or d.get("kick_duck") or d.get("leftover"):
                keep.append(d)                 # leftover dips are already sized for the mode
                continue
            if mode == "None":
                continue
            scale, cap = MASK_DIP_SET.get(mode, MASK_DIP_SET["Medium"])[:2]
            d["range_db"] = -round(min(abs(d["range_db"]) * scale, cap), 1)
            if abs(d["range_db"]) >= 0.5:
                keep.append(d)
        r["dynamic_eq"] = keep
        if mode == "None" and r.get("ducking"):
            r["ducking"] = [x for x in r["ducking"] if "lead vocal" not in x.get("plugin", "")]


def _assign_fat_eq(r):
    """Place EQ candidates onto Fat Channel's 4 bands; overflow goes to Pro EQ notes."""
    merged = []
    if r.get("protected"):
        # a primary part keeps its body: its own fixes are capped at -3 dB a band
        for c in r["eq_candidates"]:
            if c["gain"] < -3.0:
                c["gain"] = -3.0
                c["locked_cap"] = True
    for c in sorted(r["eq_candidates"], key=lambda c: -c["prio"]):
        hit = next((m for m in merged if abs(math.log2(m["freq"] / c["freq"])) < 1 / 3
                    and bool(m.get("shelf")) == bool(c.get("shelf"))), None)
        if hit is None:
            merged.append(dict(c))
        elif (hit["gain"] < 0) == (c["gain"] < 0):
            share = 1.0 if c.get("locked") or hit.get("locked") else 0.5
            hit["gain"] = round(clamp(hit["gain"] + c["gain"] * share, -3 if r.get("protected") else -6, 4.5), 1)
            hit["q"] = min(hit.get("q", 0.8), c.get("q", 0.8))
            if c["why"] not in hit["why"]:
                hit["why"] += "; " + c["why"]
        # opposite-sign move at the same spot: keep the higher-priority one only
    used, placed, overflow = set(), [], []

    def fits(c, b):
        if c.get("shelf"):
            return b == (1 if c["freq"] < 1000 else 4)
        return FC_BANDS[b][0] <= c["freq"] <= FC_BANDS[b][1]
    merged.sort(key=lambda c: -c.get("prio", 50))
    for k, c in enumerate(merged):
        opts = [b for b in (1, 2, 3, 4) if b not in used and fits(c, b)]
        rest = merged[k + 1:]
        # take the band the remaining moves need least, then the one centred nearest in log frequency
        opts.sort(key=lambda b: (sum(1 for o in rest if fits(o, b)),
                                 abs(math.log(c["freq"] / math.sqrt(FC_BANDS[b][0] * FC_BANDS[b][1])))))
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
        r["stages"].append(dict(stage="EQ", plugin="-", setting="Flat",
                                why="Already processed - its tone is a choice" if r.get("light")
                                else "No problems found; balance looks right for the role"))
    r["eq_overflow"] = overflow
    for c in overflow:
        r["notes"].append(f"Extra EQ (in the Pro EQ 'Fix' preset): {c['gain']:+.1f} dB @ {fmt_hz(c['freq'])} - {c['why']}")
    # move stage EQ to sit after Comp 1 in list order
    order = {"HPF": 0, "Gate/Expander": 1, "Comp 1": 2, "EQ": 3}
    r["stages"].sort(key=lambda s: order.get(s["stage"], 9))


# making room: at most this much cut on a part from clashes, in any octave and in all
ROOM_OCTAVE_DB, ROOM_TOTAL_DB = -4.0, -6.0


def _home_bands(tracks):
    """Each part's home: the third-octave band (80 Hz-8 kHz) where it holds the biggest share of the whole band,
    at its role's usual level. Supporting parts keep their home and give way elsewhere, so the carving spreads
    across the spectrum instead of every part being cut in the same low-mids."""
    from .analysis import BAND_CENTERS
    sel = (BAND_CENTERS >= 80) & (BAND_CENTERS <= 8000)
    pw = []
    for t in tracks:
        b = np.asarray(t.band_avg_db, float)
        pw.append(10 ** ((b + t.info.get("level", -10.0)) / 10))
    pw = np.array(pw)
    tot = pw.sum(axis=0) + 1e-30
    # smooth over neighbouring bands so a home is a region, not a single third
    share = pw / tot
    share = (np.roll(share, 1, axis=1) + share + np.roll(share, -1, axis=1)) / 3
    share[:, ~sel] = -1
    return {t.name: float(BAND_CENTERS[int(np.argmax(share[i]))]) for i, t in enumerate(tracks)}


def _near(f1, f2, oct_=0.5):
    return abs(math.log2(max(f1, 1) / max(f2, 1))) < oct_


def apply_conflicts(recs, tracks, conflicts, st, pair_names):
    by_name = {r["name"]: r for r in recs}
    shown = []
    home = _home_bands(tracks)
    room = {}                      # part -> [(freq, dB)] cut so far to make room

    def budget(name, f):
        cuts = room.get(name, [])
        octv = sum(g for f_, g in cuts if _near(f_, f))
        tot = sum(g for _f, g in cuts)
        return max(ROOM_OCTAVE_DB - octv, ROOM_TOTAL_DB - tot)     # <= 0: how much more cut is allowed

    def take(name, f, g):
        room.setdefault(name, []).append((f, g))
    for r_ in recs:
        r_["home_hz"] = home.get(r_["name"])
    kicks = [t for t in tracks if t.role in ("kick", "drums")]
    duck_kick = max(kicks, key=lambda t: t.m["low_hit_db"]).name if kicks else None
    for c in conflicts:
        a, b = tracks[c["ai"]], tracks[c["bi"]]
        ra, rb = by_name[a.name], by_name[b.name]
        if frozenset((a.name, b.name)) in pair_names:
            continue  # handled as a mic pair
        if c.get("kind") == "kick_bass":
            mode = st.get("kick_duck", KICK_DUCK[0])
            if mode == "Off" and c["score"] > 0.35 and a.name == duck_kick:
                shown.append(dict(c, action=f"No duck ({b.name} from {a.name}): Kick duck is set to Off"))
            if c["score"] > 0.35 and a.name == duck_kick and not rb.get("helper_bass") and mode != "Off":
                # gentle by design: 2:1 for 1-2 dB, so the bass keeps its body. The release follows how long
                # the kick's low end rings, not the tempo (a tempo-timed release is the pumping sound)
                target = 1.5 if st.get("dynamics") == "Punchy" else 1.0 if st.get("dynamics") == "Light" else 1.25
                dec = a.m.get("low_decay_ms", 0.0)
                if dec > 0:
                    rel = round(clamp(dec * 1.2, 50, 150))
                else:
                    bpm = st.get("_bpm")
                    rel = round(clamp(note_ms(bpm, 0.25) * 0.6, 50, 120)) if bpm else 80
                hp = a.m.get("low_hit_peak_db", -120.0)
                if hp > -100:
                    # at 2:1 a hit 2x target over the threshold gives the target reduction
                    thr = round(clamp(hp - 2 * target, -60, -3), 1)
                else:
                    thr = round(clamp(a.m["level_p98"] - 10, -50, -6), 1)
                # a full drum mix as the key: narrow the filter so snare/tom body can't trigger the duck
                lo, hi = (40.0, 120.0) if a.role == "drums" or light(a) else (30.0, 150.0)
                # first choice: a Pro EQ dynamic band on the bass at the kick's note, keyed from the kick - only
                # the boom steps aside, the bass's pick and note definition are untouched
                kf = a.m.get("low_peak_hz") or 60.0
                kf = round(clamp(kf, 45, 100))
                rng = {"Light": -1.5, "Punchy": -2.5}.get(st.get("dynamics"), -2.0)
                kthr = round(clamp((hp if hp > -100 else a.m["level_p98"] - 4) - 6, -60, -6), 1)
                if not mode.startswith("Compressor"):
                    rb["dynamic_eq"].append(dict(
                        freq=kf, range_db=rng, q=1.4, key=a.name, kick_duck=True, threshold=kthr,
                        why=f"Kick key trick: the bass dips about {-rng:g} dB around {fmt_hz(kf)} on each kick "
                            f"hit, keeping its body and attack (bass sounding on {c['score'] * 100:.0f}% of kick hits)"))
                # fallback if the bass's Pro EQ is busy with its own fixes
                rb["_kick_comp"] = dict(
                    source=a.name, plugin="Compressor (sidechain from kick)",
                    comp=dict(threshold=thr, ratio=2.0, knee=3.0, attack_ms=1.0, release_ms=rel, makeup=0.0,
                              sc_filter=True, sc_low=lo, sc_high=hi, lookahead=True, mix=1.0),
                    setting=f"Threshold {thr} dB, 2:1, attack 1 ms, release {rel} ms (follows the kick's decay), "
                            f"look ahead, sidechain filter {lo:.0f}-{hi:.0f} Hz (only the kick's low end triggers "
                            f"it); about {target:g} dB on a typical kick hit - gentle, so the bass keeps its body",
                    why=f"Bass is sounding on {c['score'] * 100:.0f}% of kick hits at 40-125 Hz")
                if mode.startswith("Compressor"):
                    rb.setdefault("ducking", []).insert(0, rb.pop("_kick_comp"))
                    shown.append(dict(c, action=f"Duck {b.name} from {a.name} (Compressor, sidechain from the kick)"))
                else:
                    shown.append(dict(c, action=f"Duck {b.name}'s low end from {a.name} (Pro EQ keyed from the kick)"))
            continue
        if c["score"] < 0.35:
            continue
        if {a.role, b.role} in ({"kick", "bass"}, {"drums", "bass"}):
            continue
        def rank(t, other):
            # protection wins a clash, except against the lead vocal, or kick/bass in their own low end
            p_ = protected(t) and not (other.role == "lead_vocal" and t.role != "lead_vocal") \
                and not (other.role in ("kick", "bass") and c["center"] < 250)
            return (p_, prio(t))
        win, lose = (a, b) if rank(a, b) >= rank(b, a) else (b, a)
        rw, rl = by_name[win.name], by_name[lose.name]
        if light(lose) and lose.role != win.role and win.role == "lead_vocal" and c["score"] >= 0.45:
            rl["dynamic_eq"].append(dict(freq=c["center"], range_db=-1.5, q=1.4, key=win.name,
                                         why="Already processed: only a light dip while the vocal sings"))
            shown.append(dict(c, action=f"{lose.name} is already processed: light 1.5 dB dynamic dip keyed from "
                                        f"{win.name} @ {fmt_hz(c['center'])}, no static cut"))
            continue
        if light(lose) and lose.role != win.role:
            shown.append(dict(c, action=f"{lose.name} is already processed - no cut on it; {win.name} keeps its place "
                                        f"by level and pan"))
            continue
        if protected(lose) and lose.role != win.role:
            if win.role == "lead_vocal" and c["score"] >= 0.45:
                rl["dynamic_eq"].append(dict(freq=c["center"], range_db=-2.0, q=1.4, key=win.name,
                                             why=f"Primary, so only a light dip while {win.name} sings"))
                shown.append(dict(c, action=f"{lose.name} is a primary part: light dynamic dip keyed from {win.name} "
                                            f"@ {fmt_hz(c['center'])}, no static cut"))
            elif protected(win) and c["score"] >= 0.45 and lose.role != "lead_vocal":
                # two primaries: small give-and-take - each steps back a little where the other lives
                g1 = max(-1.5, budget(lose.name, c["center"]))
                if g1 <= -0.5:
                    rl["eq_candidates"].append(dict(freq=c["center"], gain=round(g1, 1), q=1.4, prio=58,
                                                    why=f"Give and take with {win.name} (both primary) at "
                                                        f"{fmt_hz(c['center'])}"))
                    take(lose.name, c["center"], g1)
                hl = home.get(lose.name)
                msg = f"Both primary: {lose.name} {g1:+.1f} dB @ {fmt_hz(c['center'])}"
                if hl and not _near(hl, c["center"]) and win.band_avg_db is not None:
                    from .analysis import BAND_CENTERS
                    k = int(np.argmin(np.abs(np.log2(BAND_CENTERS / hl))))
                    if win.band_avg_db[k] > np.max(win.band_avg_db) - 15:
                        g2 = max(-1.0, budget(win.name, hl))
                        if g2 <= -0.5:
                            rw["eq_candidates"].append(dict(freq=hl, gain=round(g2, 1), q=1.4, prio=56,
                                                            why=f"Give and take with {lose.name} (both primary): "
                                                                f"room at its home, {fmt_hz(hl)}"))
                            take(win.name, hl, g2)
                            msg += f", {win.name} {g2:+.1f} dB @ {fmt_hz(hl)} (its home)"
                shown.append(dict(c, action=msg + " - small give-and-take"))
            else:
                shown.append(dict(c, action=f"{lose.name} is a primary part - no cut; separate them by pan or arrangement"))
            continue
        persistent = c["overlap"] > 0.5 and c["score"] > 0.5
        amt = -round(clamp(1.5 + (c["score"] - 0.35) * 6, 1.5, 4.0), 1)
        important_win = win.role in ("lead_vocal", "lead_guitar") or protected(win)
        in_home_l, in_home_w = _near(home.get(lose.name, 0), c["center"]), _near(home.get(win.name, 0), c["center"])
        core_roles = ("kick", "snare", "bass", "drums", "lead_vocal", "toms")
        if lose.role != win.role and not important_win and in_home_l and not in_home_w \
                and not protected(lose) and not light(win) and win.role not in core_roles \
                and prio_label(win) != "Front":
            # the clash is in the lower part's home and not the other's: the other one gives way here
            win, lose, rw, rl = lose, win, rl, rw
        elif lose.role != win.role and in_home_l and not important_win:
            amt = max(amt, -1.5)            # both at home: only a small cut
        if lose.role == win.role:
            if win.is_stereo or lose.is_stereo or win.info["pan"] == "center":
                shown.append(dict(c, action="Same part type - level and EQ already set; no extra move"))
            else:
                shown.append(dict(c, action=f"Same part type - kept on opposite sides ({win.name} / {lose.name})"))
                rl["pan_away_from"] = win.name
            continue
        if persistent or (c["score"] >= 0.6 and not important_win):
            # supporting parts that clash only some of the time still get a small cut, so neither is forgotten
            if not persistent:
                amt = max(amt, -2.0 if c["overlap"] >= 0.3 else -1.5)
            left = budget(lose.name, c["center"])
            if left > -0.5 or (amt < left and important_win and c["score"] >= 0.45):
                if important_win and c["score"] >= 0.45:
                    # cut budget used up here: dip only while the important part plays
                    rl["dynamic_eq"].append(dict(freq=c["center"], range_db=amt, q=1.4, key=win.name,
                                                 why=f"Make room for {win.name} at {fmt_hz(c['center'])}, only while it "
                                                     f"plays ({lose.name} has had its share of fixed cuts)"))
                    shown.append(dict(c, action=f"Dynamic EQ on {lose.name} keyed from {win.name} @ "
                                                f"{fmt_hz(c['center'])} (fixed-cut budget used)"))
                else:
                    shown.append(dict(c, action=f"Left alone: {lose.name} already gave up its share of cuts here"))
                continue
            amt = round(max(amt, left), 1)
            take(lose.name, c["center"], amt)
            rl["eq_candidates"].append(dict(freq=c["center"], gain=amt, q=1.4, prio=60,
                                            why=f"Make room for {win.name} at {fmt_hz(c['center'])} (complementary)"))
            if (win.role in ("lead_vocal", "lead_guitar", "bass", "kick") or protected(win)) and st["vocal"] != "Blended" \
                    and (c["center"] >= 500 or win.role in ("bass", "kick")) \
                    and not any("Complement" in e.get("why", "") and abs(math.log2(e["freq"] / c["center"])) < 0.34
                                for e in rw["eq_candidates"]):
                # one small lift per spot (not one per conflicting part), and never in a vocal's low-mid mud zone
                rw["eq_candidates"].append(dict(freq=c["center"], gain=1.0, q=1.4, prio=30,
                                                why=f"Complement to the cut on {lose.name}"))
            action = f"Static complementary EQ: {lose.name} {amt} dB @ {fmt_hz(c['center'])}"
        elif (win.role in ("lead_vocal", "lead_guitar", "steel", "fiddle", "harmonica") or protected(win)) \
                and c["score"] >= 0.45:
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


def _kick_bass_eq(recs, tracks):
    """Kick gets its thump, bass steps aside there and keeps its definition higher up."""
    by_name = {r["name"]: r for r in recs}
    kicks = [t for t in tracks if t.role == "kick"] or [t for t in tracks if t.role == "drums"]
    basses = [t for t in tracks if t.role == "bass"]
    if not kicks or not basses:
        return
    k = max(kicks, key=lambda t: t.m["low_hit_db"])
    fk = k.m["low_peak_hz"] or 60.0
    fk = clamp(fk, 45, 100)
    if not light(k):
        by_name[k.name]["eq_candidates"].append(dict(freq=round(fk), gain=1.5, q=1.4, prio=50,
                                                 why=f"Kick owns {fmt_hz(fk)} (bass is dipped there)"))
    for b in basses:
        fb = b.m["low_peak_hz"] or 80.0
        if abs(math.log2(max(fb, 1) / fk)) < 0.25:
            fb = fk * 1.5   # bass weight sits just above the kick
        by_name[b.name]["eq_candidates"].append(dict(freq=round(fk), gain=-2.0, q=1.4, prio=58,
                                                     why=f"Leave room for the kick at {fmt_hz(fk)}"))
        by_name[b.name]["eq_candidates"].append(dict(freq=round(fb), gain=1.0, q=1.2, prio=35,
                                                     why=f"Bass weight at {fmt_hz(fb)}, beside the kick"))


def _pair_stages(recs, pairs):
    by_name = {r["name"]: r for r in recs}
    for p in pairs:
        a, b = by_name.get(p["primary"]), by_name.get(p["secondary"])
        if not a or not b:
            continue
        fixes = []
        if abs(p["corr_best"]) < 0.3:
            txt = (f"The two mics share little in common (best correlation {p['corr_best']:+.2f}), so trust your ears: "
                   f"flip polarity on {p['secondary']} and keep whichever way sounds fuller")
            p["advice"] = txt
            for r, other in ((a, p["secondary"]), (b, p["primary"])):
                r["pair"] = dict(partner=other, advice=txt)
                r["stages"].insert(0, dict(stage="Phase / time (pair)", plugin=f"With {other}", setting=txt, why=""))
            continue
        lag = p["lag_ms"]
        gain_needed = abs(p["corr_best"]) - abs(p["corr_zero"])
        p["apply_delay"], p["apply_flip"] = None, False
        if abs(lag) >= 0.05 and (gain_needed >= 0.05 or p["polarity"] < 0) and (p["low_gain_db"] >= 0.5 or abs(lag) >= 0.3):
            early = p["primary"] if lag > 0 else p["secondary"]
            p["apply_delay"] = (early, round(abs(lag), 3))
        if p["polarity"] < 0:
            p["apply_flip"] = bool(p["apply_delay"]) or abs(lag) < 0.3 or p["corr_zero"] < -0.1
            if p["apply_flip"]:
                fixes.append(f"Invert polarity on {p['secondary']}")
        if p["apply_delay"]:
            early, ms = p["apply_delay"]
            fixes.append(f"Delay {early} by {ms:.2f} ms ({abs(p['lag_samples'])} samples), the mic the sound reaches first")
        if fixes:
            txt = ("; ".join(fixes) + f". Low end of the pair gains about {p['low_gain_db']:+.1f} dB"
                   + " (both set in the Mix Prep song)")
        else:
            txt = "No fix needed - they already combine about as well as they can"
        why = (f"Correlation {p['corr_zero']:+.2f} as recorded, {p['corr_best']:+.2f} at best alignment "
               f"({lag:+.2f} ms, polarity {'inverted' if p['polarity'] < 0 else 'normal'})")
        p["advice"] = txt
        for r, other in ((a, p["secondary"]), (b, p["primary"])):
            r["pair"] = dict(partner=other, advice=txt)
            r["stages"].insert(0, dict(stage="Phase / time (pair)", plugin=f"With {other}", setting=txt, why=why))


def _transient_stage(r, t, st):
    out = []
    if light(t):
        return out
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
            thr = d.get("threshold") or round(clamp((src.m["level_p50"] if src else t.m["level_p50"]) - 8, -60, -10), 1)
            keyed.setdefault(d["key"], []).append(dict(freq=round(d["freq"]), gain=0.0, q=d["q"], dynamic=True,
                                                       threshold=thr, range=d["range_db"], why=d["why"]))
    from .proeq import assign_bands
    plans = []
    # the kick key trick shares the track's own Pro EQ when its fixes are all static (static bands ignore
    # the sidechain), so one Pro EQ keyed from the kick does both jobs
    # likewise for a vocal (or protected part) keying leftover-masking dips: one Pro EQ does the static fixes
    # and the keyed dips. The kick comes first, then the lead vocal, then whichever key has the most moves.
    kick_keys = [d["key"] for d in r["dynamic_eq"] if d.get("kick_duck")]
    order = sorted(keyed, key=lambda k: (k not in kick_keys,
                                         (tracks_by_name.get(k) is None) or tracks_by_name[k].role != "lead_vocal",
                                         -len(keyed[k])))
    if own and order and not any(m.get("dynamic") for m in own) and len(own) + len(keyed[order[0]]) <= 6:
        k0 = order[0]
        own.sort(key=lambda m: (not m.get("shelf"), m["freq"]))
        bands = assign_bands(keyed.pop(k0) + own)
        plans.append(dict(kind="Fix + duck from " + k0, sidechain=k0, bands=bands, merged=True))
        own = []
    if own:
        own.sort(key=lambda m: (not m.get("shelf"), not m.get("dynamic"), m["freq"]))
        plans.append(dict(kind="Fix", sidechain=None, bands=assign_bands(own)))
    kick_keys = {d["key"] for d in r["dynamic_eq"] if d.get("kick_duck")}
    for k, moves in sorted(keyed.items(), key=lambda kv: kv[0] not in kick_keys):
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


# parts that get a send to the optional Blend room: the close-miked band and backing vocals; not the kick, bass,
# lead vocal (it stays up front), room/overhead mics (already the room) or pads and strings beds (already wide)
BLEND_ROLES = ("bgv", "snare", "toms", "shaker", "tambourine", "percussion", "acoustic", "electric",
               "lead_guitar", "mandolin", "banjo", "steel", "dobro", "fiddle", "harmonica", "piano", "organ",
               "choir", "other")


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
        dd = depth(t)
        lvl += -2 * dd if dd > 0 else -3 * dd      # drier up front, more reverb in back
        target = "Reverb A" if t.info["family"] == "vocal" or t.role == "snare" else "Reverb B"
        sends.append(dict(fx=target, level_db=round(lvl)))
    wd = t.info["delay"]
    d = st["delay"]
    if wd > 0 and not (d == "Minimal" and t.role != "lead_vocal"):
        dbase = {"Minimal": -24, "Slapback": -18, "Rhythmic": -17, "Ambient": -15}[d]
        lvl = dbase + 20 * math.log10(wd)
        if d == "Slapback":
            if t.role in ("lead_vocal", "electric", "lead_guitar", "steel"):
                sends.append(dict(fx="Delay A", level_db=round(lvl)))
            else:
                sends.append(dict(fx="Delay B", level_db=round(lvl - 2)))
        elif d in ("Rhythmic", "Ambient") and t.role in ("lead_guitar", "steel", "electric", "piano", "dobro", "mandolin"):
            sends.append(dict(fx="Delay B", level_db=round(lvl)))
        else:
            sends.append(dict(fx="Delay A", level_db=round(lvl - 2)))
    if t.role in BLEND_ROLES:
        # the same small amount for every part, a touch more for parts placed further back
        lvl = {"Dry": -18, "Intimate": -17}.get(space, -16)
        dd = depth(t)
        lvl += -2 * dd
        sends.append(dict(fx="Blend", level_db=round(lvl)))
    from .color import color_sends
    sends += color_sends(t, st, pre_squeezed(t, st))
    return sends


def _levels(recs, tracks, st, pairs):
    """Starting faders.

    Vocals: lead at the reference, backing vocals as a group about 6 dB under it.
    Drums as one kit: kick and snare hits balanced, toms matched to the snare,
    overheads as the cymbal blend and the room under the overheads.
    Bass matched to the kick in the low band. Everything else by role and style.
    Mic pairs are treated as one instrument.
    """
    style = st["style"]
    by = {t.name: (r, t) for r, t in zip(recs, tracks)}
    pair_of = {}
    for p in pairs:
        pair_of[p["primary"]] = ("primary", p)
        pair_of[p["secondary"]] = ("secondary", p)

    def comp_gain(r):
        return r["fat"]["comp"]["gain"] * 0.5 if "comp" in r["fat"] else 0.0

    # 1) role/style/settings targets in LUFS, then faders
    for r, t in zip(recs, tracks):
        rel = t.info["level"]
        # the Vocal setting places the lead against the band: Upfront, then Balanced 1.5 dB and Blended 3 dB
        # less forward (the lead's Front placement never stacks on top of it - see step 5)
        if t.role != "lead_vocal":
            rel += {"Upfront": -0.5, "Balanced": 1.0, "Blended": 2.5}.get(st["vocal"], 0.0)
        # Supporting parts: everything but the core (lead vocal, kick, snare, bass, kit) up or down together
        if t.role not in CORE_ROLES:
            rel += SUPPORT_SHIFT.get(st.get("support", "Normal"), 0.0)
        if style in ("Country", "Folk", "Alt Folk", "Americana") and t.role in ("acoustic", "steel", "fiddle", "mandolin", "banjo", "dobro"):
            rel += 1.0
        if style == "Rock" and t.role in ("electric", "lead_guitar", "kick", "snare", "drums"):
            rel += 1.5
        if style == "Praise & Worship" and t.role in ("pad", "piano", "strings", "choir"):
            rel += 1.5
        if style == "Pop" and t.role in ("kick", "bass"):
            rel += 1.0
        if style in ("Indie Pop", "Alt Folk") and t.role in ("pad", "piano", "organ", "strings"):
            rel += 1.0
        if style == "Indie Pop" and t.role == "electric":
            rel += 1.0
        if style in ("Folk", "Americana") and t.role == "electric":
            rel -= 1.0              # folk: electrics colour the acoustic bed, they don't lead it (Alt Folk: no lift)
        if t.name in pair_of:
            side, p = pair_of[t.name]
            if p["role"] == "snare":
                rel += -1.0 if side == "primary" else -8.0     # bottom ~7 dB under top
            elif p["role"] == "kick":
                rel += -1.5 if side == "primary" else -4.5     # outside mic ~3 dB under the inside mic
            else:
                rel += -3.0                                    # two equal halves of one instrument
        target = VOCAL_REF_LUFS + rel
        r["target_lufs"] = round(target, 1)
        r["_fader"] = target - t.m["lufs"] - comp_gain(r)
        r["level_why"] = f"Measured {t.m['lufs']:.1f} LUFS -> target {target:.1f} LUFS"

    # 2) backing vocals: each part about 5 dB under the lead (a little lower when there are many)
    gap = {"Upfront": 5.0, "Balanced": 4.0, "Blended": 3.0}[st["vocal"]]
    bgvs = [(r, t) for r, t in zip(recs, tracks) if t.role == "bgv"]
    if bgvs:
        each = VOCAL_REF_LUFS - gap - (10 * math.log10(len(bgvs) / 4) if len(bgvs) > 4 else 0)
        for r, t in bgvs:
            r["target_lufs"] = round(each, 1)
            r["_fader"] = each - t.m["lufs"] - comp_gain(r)
            r["level_why"] = f"Each backing vocal ~{VOCAL_REF_LUFS - each:.0f} dB under the lead, spread left/right"

    # 2b) several bass parts (not mic pairs): one main bass owns the low end, the rest are helpers
    paired = set(pair_of)
    basses = [(r, t) for r, t in zip(recs, tracks) if t.role == "bass" and t.name not in paired]
    if len(basses) >= 2:
        main = max(basses, key=lambda rt: (rt[1].m["active_pct"], rt[1].m["mean_power_db"]))
        for r, t in basses:
            if t is main[1]:
                r["level_why"] += "; main bass (owns the low end)"
                continue
            r["_fader"] -= 4.0
            r["helper_bass"] = True
            r["eq_candidates"].append(dict(freq=120, gain=-4.0, q=0.7, shelf=True, prio=72, locked=True,
                                           why=f"Helper bass: lows left to {main[1].name}"))
            r["level_why"] += f"; helper bass ~4 dB under {main[1].name}"

    # 3) drum kit as one instrument (hit levels = loudest 300 ms moments)
    def hit(names):
        return _pow_sum([by[n][1].m["level_p98"] + by[n][0]["_fader"] for n in names])
    snares = [t.name for t in tracks if t.role == "snare"]
    kicks = [t.name for t in tracks if t.role == "kick"]
    if snares and kicks:
        delta = hit(snares) - hit(kicks)
        for n in kicks:
            by[n][0]["_fader"] += delta
            by[n][0]["level_why"] = "Kick hits balanced with the snare hits"
    toms = [(r, t) for r, t in zip(recs, tracks) if t.role == "toms"]
    if snares and toms:
        sh = hit(snares)
        loudest = max(t.m["level_p98"] for _, t in toms)
        loudest_lufs = max(t.m["lufs"] for _, t in toms)
        real = []
        for r, t in toms:
            if len(toms) > 1 and (t.m["level_p98"] < loudest - 12 or t.m["lufs"] < loudest_lufs - 12):
                r["bleed"] = True
                r["notes"].append("Mostly bleed: hardly any tom hits on this track. Strip the silence or mute it "
                                  "rather than turning it up")
            else:
                r["_fader"] = sh - 6.0 - t.m["level_p98"]
                r["level_why"] = "Tom hits about 6 dB under the snare hits"
                real.append(r["_fader"])
        for r, t in toms:
            if r.get("bleed"):
                r["_fader"] = (sum(real) / len(real)) if real else r["_fader"]
                r["level_why"] = "Mostly bleed: left at the other toms' fader, not boosted"
    ohs = [(r, t) for r, t in zip(recs, tracks) if t.role == "overheads"]
    oh_level = _pow_sum([t.m["lufs"] + r["_fader"] for r, t in ohs]) if ohs else None
    for r, t in zip(recs, tracks):
        if t.role == "overheads":
            r["level_why"] = "Overheads set the cymbal level, blended under the close mics"
        if t.role == "room" and oh_level is not None:
            cap = oh_level - 5.0 - t.m["lufs"]
            if r["_fader"] > cap:
                r["_fader"] = cap
            r["level_why"] = "Room blended about 5 dB under the overheads"

    # 3b) a drum mix is set by its hits too, like kick and snare tracks: its loudest moments sit where a
    # separately-miked kit's hits sit, ~2 dB under the lead vocal's loudest moments. Very dynamic drum mixes
    # (peaks far above the average) read low in LUFS, so the average alone would push them too hot.
    leads = [(r, t) for r, t in zip(recs, tracks) if t.role == "lead_vocal"]
    if leads:
        lead_hit = _pow_sum([t.m["level_p98"] + r["_fader"] for r, t in leads])
        for r, t in zip(recs, tracks):
            if t.role == "drums":
                cap = (lead_hit + KIT_UNDER_LEAD + {"Upfront": 0.0, "Balanced": 1.5, "Blended": 3.0}.get(st["vocal"], 0.0)
                       - t.m["level_p98"])
                if r["_fader"] > cap + 0.5:
                    r["notes"].append(f"Held {r['_fader'] - cap:.1f} dB under its average-loudness level: its hits "
                                      f"set the level (peaks {t.m['peak_db'] - t.m['lufs']:.0f} dB above its average)")
                    r["_fader"] = cap
                    r["level_why"] = "Drum mix's loudest moments about 5.5 dB under the lead vocal's"

    # 4) bass matched to the kick in the 40-125 Hz band (within 3 dB of its role level). With a drum mix
    # and no separate kick, the drum mix's low end (mostly kick) is the reference - same rule either way.
    low_ref = kicks or [t.name for t in tracks if t.role == "drums"]
    if low_ref:
        k_low = _pow_sum([by[n][1].m["low_hit_db"] + by[n][0]["_fader"] for n in low_ref])
        for r, t in zip(recs, tracks):
            if t.role == "bass":
                # +2 dB over a kick track; over a whole drum mix's low end +5.5 (set by ear on Running to You)
                want = k_low + (2.0 if kicks else 5.5) - t.m["low_hit_db"]
                r["_fader"] = clamp(want, r["_fader"] - 3, r["_fader"] + 3)
                r["level_why"] = ("Bass low end sitting just above the kick's, kick and bass deconflicted by EQ and "
                                  "ducking" if kicks else "Bass low end sitting just above the drum mix's kick")

    # 4b) late layers: a part that only comes in for part of the song on top of parts of the same family
    # that already carry it (EG 3/4 doubling EG 1/2 in the last chorus) adds energy, it doesn't lead:
    # keep it about 5 dB under the established parts while they play together
    _late_layers(recs, tracks)
    # 5) front/back and limits
    for r, t in zip(recs, tracks):
        pl = prio_label(t)
        if t.role == "lead_vocal":
            r["_fader"] += 3.0 * min(0.0, depth(t))      # the Vocal setting sets how forward; Back still sinks it
        else:
            r["_fader"] += 3.0 * depth(t)
    # clicky percussion: integrated LUFS under-reads short hits (a quarter-note stick reads very quiet),
    # so its hits may not stand out above the other percussion's hits
    PERC = ("percussion", "shaker", "tambourine")
    perc = [(r, t) for r, t in zip(recs, tracks) if t.role in PERC]
    snap = {id(t): r["_fader"] for r, t in perc}
    # judged by how loud the hits sound (100 ms windows), not the single loudest sample: one stray click on a
    # shaker made it look like a stick part and pulled it 4-7 dB down
    hit = {id(t): t.m.get("hit_lufs", t.m["peak_db"]) for r, t in perc}
    crest = {id(t): hit[id(t)] - t.m["lufs"] for r, t in perc}
    for r, t in perc:
        if protected(t):
            continue
        others = [t2 for r2, t2 in perc if t2 is not t]
        if not others or crest[id(t)] < float(np.median([crest[id(t2)] for t2 in others])) + 3.0:
            continue     # only parts whose loudness reading is out of line with their hits
        peers = [snap[id(t2)] + hit[id(t2)] for t2 in others]
        cap = float(np.median(peers)) - hit[id(t)] - (1.5 * max(0.0, -depth(t)))
        if r["_fader"] > cap + 0.5:
            r["_fader"] = cap
            r["level_why"] += "; held so its hits don't stand out above the other percussion"
    # a track that needs a huge boost is nearly silent or only clicks: don't let it set the whole mix
    for r, t in zip(recs, tracks):
        if r["_fader"] > 10.0 and t.role != "lead_vocal":
            r["_fader"] = 10.0
            r["level_why"] += "; boost limited to +10 dB (very quiet track - raise its clip gain if it needs more)"
    leads = [(r, t) for r, t in zip(recs, tracks) if t.role == "lead_vocal"]
    if leads:
        lr, lt = leads[0]
        lead_hit = lt.m["level_p98"] + lr["_fader"]
        for r, t in zip(recs, tracks):
            if t.role in ("lead_vocal", "kick", "snare", "toms", "bass", "overheads", "room", "drums"):
                continue
            vroom = {"Upfront": -3.0, "Balanced": -1.5, "Blended": 0.0}.get(st["vocal"], -3.0)
            room = (0.0 if protected(t) else vroom + 3.0 * min(0.0, depth(t)))
            cap = lead_hit + room - t.m["level_p98"]
            if r["_fader"] > cap + 0.5:
                r["_fader"] = cap
                r["level_why"] += "; capped so its loudest moments stay under the lead vocal"
    top = max(r["_fader"] for r in recs)
    # gain staging: the summed mix lands in the pre-master range (Waves: -23..-18 LUFS, peaks -6..-3 dBTP), lower
    # for the more dynamic settings - an unlimited mix peaks ~14-17 dB over its loudness. Master for streaming
    # makes the level back up with the Main makeup; mastering engineers get headroom to work with.
    raw = 10 * math.log10(sum(10 ** ((t.m["lufs"] + r["_fader"]) / 10) for r, t in zip(recs, tracks)))
    tgt = MIX_LEVEL.get(st["dynamics"], -20.0)
    shift = min(6.0 - top, tgt - raw)
    st["_mix_level"] = dict(target=tgt, before=round(raw, 1))
    st["_fader_shift"] = round(shift, 1)
    for r, t in zip(recs, tracks):
        r["_fader"] += shift
        pl = prio_label(t)
        if t.role == "lead_vocal" and pl == "Front":
            r["level_why"] += f"; forward as the {st['vocal']} vocal setting places it (Front doesn't add more)"
        elif pl != "Normal":
            r["level_why"] += f"; {pl.lower()} in the mix"
        if abs(shift) >= 0.5:
            r["level_why"] += (f"; whole mix {shift:+.1f} dB so it sums to about {tgt:.0f} LUFS (pre-master headroom)"
                               if abs(shift - (tgt - raw)) < 0.05 else
                               f"; whole mix shifted {shift:.1f} dB so no fader goes above +6")
        g = r.pop("_fader")
        r["fader_db"] = round(clamp(g, -60, 10), 1)
        if g < -40:
            r["notes"].append(f"Very hot track ({g:+.0f} dB): lower its clip gain instead of riding the fader that low")


LAYER_UNDER = 5.0


def _late_layers(recs, tracks):
    n = min(len(t.frame_active) for t in tracks)
    pw = [(10 ** (t.band_db[:, :n] / 10)).sum(axis=0) for t in tracks]
    act = [t.frame_active[:n] for t in tracks]
    # how much of the song a part covers, in ~4 s blocks (a click loop is 'on' all song even between hits)
    blk = max(int(4.0 / tracks[0].frame_dt), 1)

    def cover(a):
        b = [a[k:k + blk].mean() > 0.05 for k in range(0, n, blk)]
        return float(np.mean(b)) if b else 0.0
    share = [cover(a) for a in act]
    fam = [PAN_FAMILY.get(t.role) or t.role for t in tracks]
    for i, (r, t) in enumerate(zip(recs, tracks)):
        if t.role in ("lead_vocal", "bgv", "choir", "lead_guitar", "kick", "snare", "toms", "bass", "overheads",
                      "room", "drums", "hats") or protected(t) \
                or share[i] > 0.4 or act[i].sum() < 20:
            continue
        est = [j for j in range(len(tracks)) if j != i and fam[j] == fam[i] and share[j] >= share[i] + 0.15
               and (act[j] & act[i]).sum() >= 0.6 * act[i].sum()]
        if not est:
            continue
        both = act[i] & np.any([act[j] for j in est], axis=0)
        if both.sum() < 20:
            continue
        lay = 10 * np.log10(pw[i][both].mean() + 1e-30) + recs[i]["_fader"]
        ref = max(10 * np.log10(pw[j][both].mean() + 1e-30) + recs[j]["_fader"] for j in est)
        want = ref - LAYER_UNDER
        if lay > want + 0.5:
            recs[i]["_fader"] -= float(lay - want)
            names = ", ".join(tracks[j].name for j in est)
            recs[i]["level_why"] += (f"; comes in late on top of {names} (plays {share[i] * 100:.0f}% of the song) - "
                                     f"an energy layer, kept ~{LAYER_UNDER:.0f} dB under them")
            recs[i]["layer"] = True


SPREAD_LONE = ("mandolin", "banjo", "dobro", "steel", "fiddle", "harmonica")
PAN_FAMILY = {"acoustic": "guitars", "electric": "guitars", "lead_guitar": "leads", "steel": "leads",
              "dobro": "leads", "fiddle": "leads", "harmonica": "leads", "mandolin": "strings", "banjo": "strings",
              "piano": "keys", "organ": "keys", "pad": "keys", "strings": "keys", "choir": "keys",
              "toms": "toms", "bgv": "bgv", "percussion": "perc", "hats": "perc", "other": "other",
              "shaker": "perc", "tambourine": "perc",
              "room": None, "overheads": None}


def _pans(recs, tracks, st, pairs):
    """Same rules as the track list: see default_pans(). Track-list choices win."""
    entries = [dict(name=t.name, role=t.role, stereo=bool(t.is_stereo),
                    narrow=t.m.get("width_db", -99.0) < -12.0) for t in tracks]
    pans = default_pans(entries, st["panning"])
    secondary = {p["secondary"]: p["primary"] for p in pairs}
    by_name = {r["name"]: r for r in recs}
    for r, t, pv in zip(recs, tracks, pans):
        r["pan"] = pv
        r["pan_note"] = ("Stereo track: centered, its own width does the spreading" if t.is_stereo else
                         "Anchor in the center" if pv == 0 and t.info["pan"] == "center" else
                         "Centered (no partner to balance it against)" if pv == 0 else
                         "Spread with its partner(s), same width for every pair")
    for name, prim in secondary.items():
        if name in by_name and prim in by_name:
            by_name[name]["pan"] = by_name[prim]["pan"]
            by_name[name]["pan_note"] = f"Same position as {prim} (one instrument)"
    for r, t in zip(recs, tracks):
        ov = (getattr(t, "override", {}) or {}).get("pan")
        if ov not in (None, "", "Auto"):
            r["pan"] = int(ov)
            r["pan_note"] = "Set in the track list"
    for r in recs:
        r["pan_text"] = fmt_pan(r["pan"])
        r["pan_value"] = round(0.5 + r["pan"] / 200.0, 3)   # Studio Pro scripting scale 0..1


def mono_check(recs, tracks):
    """How each part's level changes when the mix is folded to mono (constant-power pan law)."""
    rows, issues = [], []
    for r, t in zip(recs, tracks):
        if t.is_stereo:
            ch, low = t.m.get("mono_loss_db", 0.0), t.m.get("mono_loss_low_db", 0.0)
        else:
            th = (r["pan"] + 100) / 200 * math.pi / 2
            ch = 10 * math.log10(max(2 * ((math.cos(th) + math.sin(th)) / 2) ** 2, 1e-9))
            low = ch
        r["mono_change_db"] = round(ch, 1)
        rows.append((r["name"], round(ch, 1)))
        if t.is_stereo and ch < -4.0:
            issues.append(f"{r['name']}: drops {ch:.1f} dB in mono - its two sides partly cancel. Narrow its "
                          f"width, or check that one side isn't polarity-flipped or delayed")
        elif t.is_stereo and low < -2.0 and t.role in ("bass", "kick", "pad", "organ", "piano", "strings"):
            issues.append(f"{r['name']}: low end drops {low:.1f} dB in mono - keep its lows (below ~150 Hz) mono")
        elif not t.is_stereo and ch <= -2.5 and prio(t) >= 60:
            issues.append(f"{r['name']}: panned {r['pan_text']}, sits {abs(ch):.1f} dB lower in mono than centered parts. "
                          f"Normal for a hard-panned part; if it vanishes in mono, pull it in to 70-80")
    worst = min((c for _, c in rows), default=0.0)
    summary = ("Clean: every part keeps its level within 2 dB when folded to mono" if worst > -2.0 else
               "Mostly clean: panned parts drop a little in mono (expected)" if worst > -3.5 and not any("cancel" in i for i in issues)
               else "Check: some parts lose level in mono (see below)")
    return dict(summary=summary, issues=issues, changes=rows)


def master_bus(recs, tracks, st, bpm):
    """Gentle glue compressor for Main, plus limiter advice."""
    raw = 10 * math.log10(sum(10 ** ((t.m["lufs"] + r["fader_db"]) / 10) for r, t in zip(recs, tracks)))
    est = raw - 1.5
    ratio = {"Light": 1.25, "Natural": 1.5, "Balanced": 2.0, "Controlled": 3.0, "Punchy": 2.0}[st["dynamics"]]
    attack = 30.0 if st["dynamics"] != "Punchy" else 30.0
    release = clamp(note_ms(bpm, 0.5), 100, 400) if bpm else 200.0
    thr = round(clamp(est + 2.0, -40, -6), 1)
    comp = dict(threshold=thr, ratio=ratio, knee=6.0, attack_ms=attack, release_ms=round(release),
                makeup=1.0, mix=1.0, sc_filter=True, sc_low=100.0, sc_high=20000.0)
    text = (f"Compressor on Main: threshold {thr} dB, {ratio}:1, soft knee, attack {attack:.0f} ms, release "
            f"{release:.0f} ms (timed to the song), sidechain low cut 100 Hz so the kick doesn't pump it, makeup +1 dB. "
            f"Aim for 1-2 dB of gain reduction on the loudest parts - adjust the threshold by the meter.")
    lim = ("Limiter after it: ceiling -1 dB, threshold -1 dB, so it only catches stray peaks and doesn't squash "
           "the mix; bypass it when you export for a separate mastering stage")
    out = dict(comp=comp, text=text, limiter=lim, est_lufs=round(est, 1), master=None)
    tgt = master_target(st.get("master"), st.get("reference"))
    gain_only = not st.get("main_comp", True)
    if gain_only:
        comp.update(threshold=0.0, ratio=1.0, knee=6.0, sc_filter=False, makeup=0.0)
        text = ("Main Compressor turned off in Mix Prep: left as you have it" if tgt is None else
                "Main Compressor at 1:1 - no compression, used only as a clean gain stage into the limiter, makeup +1 dB")
        out["text"] = text
        if tgt is None:
            out["comp"] = None
    if tgt is not None and is_premaster(st.get("master")):
        # pre-master: no limiting at all - the Main fader sets the level, the export is measured to make it exact.
        # Unlimited mixes usually peak 13-17 dB over their loudness, so aim at -20 LUFS first: peaks land near -6
        est = raw + (0.5 if gain_only else 1.0) - 0.5
        g = round(clamp(-20.0 - est, -18.0, 6.0), 1)
        out["master"] = dict(target=tgt, premaster=True, main_gain=g, est_before=round(raw, 1), from_export=False)
        out["limiter"] = (f"Pre-master: no limiting. The Main fader is set to {g:+.1f} dB so the mix lands around "
                          f"-20 LUFS with peaks near -6 dBTP (estimate from the stems). Bypass the Limiter on Main "
                          f"before you export (Mix Prep leaves it at 0 dB, where it doesn't touch a mix peaking at "
                          f"-6). Export, then use 'Fine-tune master from an export' to set -18 LUFS or peaks of "
                          f"-6 dBTP, whichever comes first.")
    elif tgt is not None:
        # exported mixes (no limiting) have landed at the stems' summed loudness + makeup - 0.5 dB on average
        # (7 exports of Lies and Fighter, spread +/-1.5 dB); the limiter takes back ~0.5 dB more
        need = tgt - raw + (0.5 if gain_only else 1.0)     # no glue = no gain reduction to make up
        mk = round(clamp(need, 0.0, 12.0), 1)
        comp["makeup"] = mk
        short = need - mk
        out["master"] = dict(target=tgt, makeup=mk, est_before=round(raw, 1), ceiling=-1.0, from_export=False,
                             short=round(short, 1) if short > 0.5 else 0.0)
        out["text"] = text.replace("makeup +1 dB", f"makeup +{mk:.1f} dB (drives the limiter toward {tgt:.0f} LUFS)")
        out["comp"] = comp
        out["limiter"] = (f"Limiter after the Pro EQ: ceiling -1 dB, True Peak on, threshold 0 - the Compressor's "
                          f"makeup gain pushes into it. Mix measured from the stems at about {raw:.1f} LUFS, so "
                          f"+{mk:.1f} dB aims at {tgt:.0f} LUFS (estimate, +/- 2 dB). Keep the limiter ON when you "
                          f"export; for an exact level, export once and use 'Fine-tune master from an export'.")
        if st.get("reference") and str(st.get("master", "")).startswith("Match"):
            out["limiter"] += f" Target taken from the reference track ({st['reference']['lufs']:.1f} LUFS)."
        if out["master"]["short"]:
            out["limiter"] += (f" The makeup stops at +12 dB, {short:.1f} dB short of the target: the mix is very "
                               f"quiet - raise the track levels (or normalize the tracks) first.")
    from . import multiband
    mb = multiband.plan(tracks, recs, st, bpm, raw, note_ms)
    out["multiband"] = mb
    if mb and out.get("comp") and out["comp"]["ratio"] > 1 and mb["strength"] in ("Medium", "Firm"):
        # the multiband does part of the smoothing: the glue Compressor eases off so the two don't stack
        lift = 2.0 if mb["strength"] == "Medium" else 3.0
        out["comp"]["threshold"] = round(min(-6.0, out["comp"]["threshold"] + lift), 1)
        out["text"] += (f" With the Multiband Dynamics at {mb['strength']}, the glue threshold sits {lift:.0f} dB "
                        f"higher ({out['comp']['threshold']} dB) so the two don't stack.")
    return out


def build_plan(result, settings):
    st = dict(DEFAULTS)
    st.update({k: v for k, v in settings.items() if v not in (None, "")})
    tracks = result["tracks"]
    bpm = st.get("bpm") or result.get("bpm_estimate")
    bpm_source = "entered" if st.get("bpm") else ("estimated" if bpm else "unknown")
    st["_bpm"] = bpm
    st["_sections"] = result.get("sections") or []
    ctx = dict(settings=st, bpm=bpm)
    pairs = result.get("pairs", [])
    pair_names = {frozenset((p["primary"], p["secondary"])) for p in pairs}
    # tracks without a placement from the track list (e.g. command line) get the default soundstage
    _dp = default_places([dict(name=t.name, role=t.role, rms_db=t.m.get("lufs", -60)) for t in tracks], st["style"])
    for t, pl in zip(tracks, _dp):
        ov = getattr(t, "override", None)
        if ov is None or not isinstance(ov, dict):
            t.override = ov = {}
        if ov.get("depth") is None and not ov.get("priority"):
            ov["priority"] = pl
    _mark_processed(tracks, st)
    recs = [plan_track(t, ctx) for t in tracks]
    for r, t in zip(recs, tracks):
        r["priority"] = prio_label(t)
        r["depth"] = depth(t)
        r["protected"] = protected(t)
    _depth_tone(recs, tracks)
    _pn = {p["primary"] for p in pairs} | {p["secondary"] for p in pairs}
    _bs = [(r, t) for r, t in zip(recs, tracks) if t.role == "bass" and t.name not in _pn]
    if len(_bs) >= 2:
        _main = max(_bs, key=lambda rt: (rt[1].m["active_pct"], rt[1].m["mean_power_db"]))
        for r, t in _bs:
            if t is not _main[1]:
                r["helper_bass"] = True
    _kick_bass_eq(recs, tracks)
    conflicts = apply_conflicts(recs, tracks, result["conflicts"], st, pair_names)
    _levels(recs, tracks, st, pairs)
    from .timefit import fit as fit_in_time
    time_fit = fit_in_time(tracks, recs, st, prio_label)
    _throttle_eq(tracks, recs, st)
    mix_balance = balance(tracks, recs, st, prio, pairs)
    spectral_manage(recs, tracks)
    leftover = None
    mode = st.get("mask_dips", "Medium")
    if mode in MASK_DIP_SET:
        from .unmask import leftover_masking
        try:
            leftover = leftover_masking(tracks, recs, st, *MASK_DIP_SET[mode][2:])
        except Exception as e:                  # an improvement, never a reason to fail the run
            leftover = dict(moves=[], error=str(e))
    _mask_dip_strength(recs, mode)
    for r, t in zip(recs, tracks):
        _assign_fat_eq(r)
        r.setdefault("ducking", [])
        if r.get("_kick_comp"):
            busy = any(not p["sidechain"] for p in _proeq_plans(r, t, {x.name: x for x in tracks}))
            # (a merged Fix + kick plan has a sidechain, so it isn't "busy")
            if busy:
                r["dynamic_eq"] = [d for d in r["dynamic_eq"] if not d.get("kick_duck")]
                r["ducking"].insert(0, r["_kick_comp"])
                r["notes"].append("Pro EQ is busy with this track's own fixes, so the kick duck uses the "
                                  "Compressor instead (2:1, gentle)")
        r.pop("_kick_comp", None)
        # one Compressor per channel: a duck wins over Comp 2 (Fat Channel already levels the track)
        ducks = [d for d in r["ducking"] if d.get("comp")]
        r["ducking"] = ducks[:1] + [d for d in r["ducking"] if not d.get("comp")]
        if "_repair_comp" in r:
            c2 = None if ducks else r.pop("_repair_comp")
            r.pop("_repair_comp", None)
        else:
            c2 = None if ducks or light(t) else _comp2_text(t, st, bpm)
        r["comp2"] = c2[2] if c2 else None
        if ducks:
            d = ducks[0]
            r["stages"].append(dict(stage="Comp 2 / Duck", plugin=f"Compressor, sidechain from {d['source']}",
                                    setting=d["setting"], why=d["why"] + " (this track's Compressor ducks instead of gluing)"))
        else:
            r["stages"].append(dict(stage="Comp 2 / Duck", plugin=c2[0] if c2 else "-",
                                    setting=c2[1] if c2 else "Off", why="" if c2 else "Not needed for this role/dynamics"))
        # one Pro EQ per channel: its own fixes first; a vocal-keyed EQ only when there is nothing to fix
        plans = _proeq_plans(r, t, {x.name: x for x in tracks})
        own = [p for p in plans if not p["sidechain"] or p.get("merged")]
        keep = own[:1] or plans[:1]
        dropped = [p for p in plans if p not in keep]
        if dropped:
            keep_keys = {p["sidechain"] for p in keep}
            r["dynamic_eq"] = [d for d in r["dynamic_eq"] if d["key"] == "self" or d["key"] in keep_keys]
            r["notes"].append("Keyed EQ from " + ", ".join(p["sidechain"] for p in dropped)
                              + " left out: this channel's Pro EQ is busy with its own fixes")
        r["proeq"] = keep
        tx = _transient_stage(r, t, st)
        r["stages"].append(dict(stage="Transient / Sibilance / Harshness",
                                plugin="Pro EQ (dynamic) / Compressor" if tx else "-",
                                setting=" | ".join(tx) if tx else "None needed", why=""))
        m = _mod(t, st)
        r["stages"].append(dict(stage="Mod FX", plugin=m.split(",")[0] if m else "-", setting=m or "None", why=""))
        r["sends"] = _sends(t, st)
        dl = [s for s in r["sends"] if s["fx"].startswith("Delay")]
        rv = [s for s in r["sends"] if s["fx"].startswith("Reverb")]
        r["stages"].append(dict(stage="Delay", plugin="Send" if dl else "-",
                                setting=", ".join(f"{s['fx']} at {s['level_db']} dB" for s in dl) or "None", why=""))
        r["stages"].append(dict(stage="Reverb", plugin="Send" if rv else "-",
                                setting=", ".join(f"{s['fx']} at {s['level_db']} dB" for s in rv) or "None", why=""))
        r.setdefault("ducking", [])
    _pans(recs, tracks, st, pairs)
    _pair_stages(recs, pairs)
    mono = mono_check(recs, tracks)
    master = master_bus(recs, tracks, st, bpm)
    for r in recs:
        r["stages"].append(dict(stage="Pan", plugin="Channel pan", setting=r["pan_text"], why=r["pan_note"]))
        r["stages"].append(dict(stage="Level", plugin="Fader", setting=f"{r['fader_db']:+.1f} dB",
                                why=r.pop("level_why", "")))
        r["_vs_eq"] = r.pop("eq_candidates", None) or []
        r.pop("eq_overflow", None)
    from .automation import plan_automation
    automation = plan_automation(tracks, recs, st, result["sections"], depth, bpm)
    from .sendauto import plan_sends
    send_automation = plan_sends(tracks, recs, st, result["sections"], bpm)
    # a learned style: families moved toward it on the balance as it finally stands, then the checks measure it
    from .learnstyle import apply_levels as _style_levels, compare as _style_compare
    style_nudges = _style_levels(tracks, recs, st, lambda name, d: _nudge(
        recs, automation, name, d, f"Fader {d:+.1f} dB toward the learned {st.get('custom_name')} style"))
    vocal_space, balance_chk = _self_checks(tracks, recs, st, automation)
    try:
        learned = _style_compare(tracks, recs, st)
        if learned is not None:
            learned["nudges"] = style_nudges
    except Exception as e:                  # a report, never a reason to fail the run
        learned = dict(name=st.get("custom_name"), songs=0, rows=[("-", f"Not compared ({e})")], nudges=style_nudges)
    mono_first = st.pop("_mono_first", None)
    translation_chk = st.pop("_translation", None)
    for r in recs:
        r.pop("_vs_eq", None)
        for s_ in r["stages"]:              # late moves (gentle fixes, a learned style): the Level line shows the final fader
            if s_["stage"] == "Level":
                s_["setting"] = f"{r['fader_db']:+.1f} dB"
    for r, t in zip(recs, tracks):          # the VCA picked in the track list (else the family by role)
        if getattr(t, "file_name", None):
            r.setdefault("notes", []).insert(0, f"Plays the file {t.file_name} - that's the clip on this track in the song")
        if "crest_peak" in t.m:
            r["crest"] = dict(peak=round(t.m["crest_peak"], 1), rms10=round(t.m.get("crest_rms10", 0.0), 1))
        v_ = (getattr(t, "override", {}) or {}).get("vca")
        if v_:
            r["vca"] = v_
    st.pop("_bpm", None)
    st.pop("_sections", None)
    fader_shift = st.pop("_fader_shift", 0.0)
    st["_color_picked"] = any(((getattr(t, "override", {}) or {}).get("color") or "Auto") not in ("Auto", "None")
                              for t in tracks)
    return dict(settings=st, bpm=bpm, automation=automation, send_automation=send_automation, mix_balance=mix_balance, time_fit=time_fit, fader_shift=fader_shift, mono=mono, vocal_space=vocal_space, balance=balance_chk, mono_first=mono_first, leftover=leftover, translation=translation_chk, learned=learned, vca_mode=st.get("vca", "By family"),
                master=master, bpm_source=bpm_source, fx_channels=build_fx_channels(st, bpm),
                tracks=recs, conflicts=conflicts, skipped=result.get("skipped", []), pairs=pairs, sections=result["sections"],
                activity=np.asarray(result["activity"]).tolist(), block_s=result["block_s"])


# ------------------------------------------------------------------ track-list defaults
FRONT_ROLES = ("kick", "snare", "bass", "lead_vocal", "drums")
BACK_ROLES = ("bgv", "pad", "strings", "choir", "organ", "room", "percussion", "shaker", "tambourine", "other")
KEY_ORDER = {
    "Country": ("acoustic", "electric", "piano", "steel"), "Folk": ("acoustic", "piano", "mandolin"),
    "Alt Folk": ("acoustic", "piano", "electric"), "Americana": ("acoustic", "electric", "piano"),
    "Praise & Worship": ("piano", "acoustic", "electric"), "Pop": ("piano", "electric", "acoustic"),
    "Indie Pop": ("electric", "piano", "acoustic"), "Rock": ("electric", "piano", "acoustic"),
    "Ballad": ("piano", "acoustic", "electric"),
    "Hip-Hop / Trap": ("piano", "synth", "electric"),
}


def default_places(entries, style):
    """entries: list of dict(name, role, rms_db). Returns Front/Normal/Back per entry.
    Front: the lead vocal. Normal: the band (drums, bass, guitars, keys). Back: backing vocals, choir,
    strings, pads, organ, room mics, percussion, loops and effects."""
    out = []
    for e in entries:
        if e["role"] == "lead_vocal":
            out.append("Front")
        elif e["role"] in BACK_ROLES:
            out.append("Back")
        else:
            out.append("Normal")
    return out


def default_pans(entries, strategy, coarse=False):
    """entries: list of dict(name, role, stereo). Returns pan values (-100..100).
    Center: stereo tracks, kick, snare, bass, vocals' lead, rooms, overheads, anything without a partner.
    Spread: parts with a partner of the same kind (guitars, keys, toms, backing vocals...), or named L/R.
    Two mics of one source (DI/amp, in/out, top/bottom) share one position."""
    from .roles import pair_word, side_hint
    # uniform spreads: every pair at the same width (vocal stacks L50/R50, guitars hard L/R)
    wide = {"Natural stage": 50, "Wide": 50, "LCR": 100, "Narrow": 30}.get(strategy, 50)
    gtr = {"Natural stage": 100, "Wide": 100, "LCR": 100, "Narrow": 50}.get(strategy, 100)
    pans = [0] * len(entries)
    # mic pairs: the second mic follows the first
    follow = {}
    for i, a in enumerate(entries):
        wa, ba = pair_word(a["name"])
        for j in range(i + 1, len(entries)):
            b = entries[j]
            wb, bb = pair_word(b["name"])
            if wa and wb and wa != wb and ba == bb and a["role"] == b["role"]:
                follow[j] = i
    cand = []
    for i, e in enumerate(entries):
        if e.get("stereo") or ROLES.get(e["role"], {}).get("pan") == "center" or i in follow:
            continue
        fam = PAN_FAMILY.get(e["role"], "other")
        side = side_hint(e["name"])
        if side == "C" or (fam is None and not side):
            continue
        cand.append((i, e["role"], fam or e["role"], side))
    # same instrument first (EG 1-4 spread among themselves); leftovers pair up within their family
    groups = {}
    by_role = {}
    for c in cand:
        by_role.setdefault(c[1], []).append(c)
    left = []
    for role, items in by_role.items():
        if len(items) >= 2 or any(c[3] for c in items):
            groups[("role", role)] = [(c[0], c[3]) for c in items]
        else:
            left += items
    fams = {}
    for c in left:
        fams.setdefault(c[2], []).append((c[0], c[3]))
    for fam, items in fams.items():
        if len(items) >= 2:
            groups[("fam", fam)] = items
    for key, items in groups.items():
        fam = key[1] if key[0] == "fam" else PAN_FAMILY.get(key[1], "other")
        amt = gtr if fam == "guitars" or (fam == "strings" and strategy in ("Wide", "LCR")) else wide
        n = len(items)
        k2 = 0
        for i, side in items:
            if side in ("L", "R"):
                sign = -1 if side == "L" else 1
            else:
                sign = -1 if k2 % 2 == 0 else 1
                k2 += 1
            pans[i] = int(sign * amt)
    if strategy in ("Wide", "LCR"):
        # Wide: a lone featured part (mandolin, banjo, resonator...) leaves the center to the lead, bass and kick -
        # it goes hard to the lighter side. A stereo file that is nearly mono counts as mono here.
        for i, e in enumerate(entries):
            if e["role"] not in SPREAD_LONE or pans[i] != 0 or i in follow or side_hint(e["name"]) == "C" \
                    or (e.get("stereo") and not e.get("narrow")):
                continue
            lean = sum(pans[j] for j, f in enumerate(entries) if j != i and not f.get("stereo")
                       and PAN_FAMILY.get(f["role"]) in ("guitars", "strings", "leads", "keys"))
            side = side_hint(e["name"])
            sign = -1 if side == "L" else 1 if side == "R" else (-1 if lean >= 0 else 1)
            pans[i] = sign * gtr
    for j, i in follow.items():
        pans[j] = pans[i]
    if coarse:
        pans = [min((-100, -50, 0, 50, 100), key=lambda c: abs(c - p)) for p in pans]
    return pans
