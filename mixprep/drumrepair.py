"""Repair a stereo drum mix (a printed kit, a loop, a generated drum track) toward a finished drum-bus sound.

Off by default: a stereo drum mix is normally left as printed. With Drum mix repair on, Mix Prep measures the kit's
octave balance against a drum-bus target for the chosen drum style and writes small moves:
  - static EQ, at most +/-3 dB a band, only where the kit is more than 1.5 dB off the target;
  - a harsh bump in 2.5-10 kHz (above the kit's own slope) gets its own cut;
  - a spiky top (hats and claps snapping out) gets a dynamic band that only dips on the spikes;
  - glue compression in the Fat Channel, and parallel compression on the Compressor's Mix knob for the styles
    that use it (none for brushes and jazz, where the dynamics are the sound).
Targets are starting points for a finished, mixed drum bus in each style (octave bands 63 Hz-16 kHz, re 1 kHz),
meant to be adjusted by ear.
"""
import numpy as np

OCT = (63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)

# octave balance re 1 kHz | parallel Mix (0 = none) | glue ratio | low cut Hz | what it is
DRUM_STYLES = {
    "Trap / Hip-Hop": dict(curve=[11.0, 6.0, 0.5, -0.5, 0.0, -1.5, -3.5, -5.5, -10.0], mix=0.30, glue=2.0, hpf=20,
                           what="808 and kick deep and loud, tight mids, crisp but smooth hats"),
    "Pop": dict(curve=[7.0, 5.0, 1.5, 0.0, 0.0, -1.5, -3.0, -5.0, -9.0], mix=0.30, glue=2.0, hpf=25,
                what="full kick, punchy snare, bright clean top"),
    "Rock": dict(curve=[5.5, 5.0, 2.5, 0.5, 0.0, -1.0, -2.5, -4.5, -8.5], mix=0.35, glue=2.5, hpf=30,
                 what="big kick and snare body, room and cymbal energy"),
    "Country": dict(curve=[4.5, 4.0, 1.5, 0.5, 0.0, -1.0, -3.0, -5.0, -9.0], mix=0.20, glue=2.0, hpf=30,
                    what="tight kick, cracking snare, clean cymbals"),
    "Folk": dict(curve=[2.5, 3.0, 1.5, 0.5, 0.0, -1.5, -3.5, -6.0, -10.0], mix=0.10, glue=1.5, hpf=35,
                 what="soft kick, natural snare, gentle cymbals"),
    "Brushes": dict(curve=[-1.0, 1.5, 1.5, 1.0, 0.0, -1.0, -2.5, -4.5, -8.0], mix=0.0, glue=1.5, hpf=40,
                    what="brush swish and soft snare body, light kick"),
    "Jazz": dict(curve=[0.0, 2.0, 1.5, 0.5, 0.0, -1.0, -2.5, -4.0, -7.5], mix=0.0, glue=0.0, hpf=35,
                 what="open, natural kit with airy ride cymbal - the dynamics are the sound"),
}
REPAIR_CHOICES = ["Off", "Match the Style"] + list(DRUM_STYLES)
FROM_STYLE = {"Country": "Country", "Folk": "Folk", "Alt Folk": "Folk", "Americana": "Country",
              "Praise & Worship": "Pop", "Pop": "Pop", "Indie Pop": "Pop", "Rock": "Rock", "Ballad": "Folk",
              "Hip-Hop / Trap": "Trap / Hip-Hop"}


def drum_style(st):
    """The drum style for repair, or None when Drum mix repair is off."""
    ch = st.get("drum_repair", "Off")
    if ch in DRUM_STYLES:
        return ch
    if ch == "Match the Style":
        return FROM_STYLE.get(st.get("style"), "Pop")
    return None


def _octaves(t):
    f = np.asarray(t.freqs)
    p = 10 ** (np.asarray(t.ltas_db) / 10)
    out = []
    for c in OCT:
        k = (f >= c / 2 ** 0.5) & (f < c * 2 ** 0.5)
        out.append(10 * np.log10(p[k].sum() + 1e-20))
    out = np.array(out)
    return out - out[OCT.index(1000)]


def _harsh_bump(t):
    """Largest third-octave bump in 2.5-10 kHz above the kit's own 1.25-12.5 kHz slope: (freq, dB)."""
    from .analysis import BAND_CENTERS
    act = t.frame_active[:t.band_db.shape[1]]
    lev = 10 * np.log10((10 ** (t.band_db[:, act] / 10)).mean(axis=1) + 1e-20)
    sel = (BAND_CENTERS >= 1250) & (BAND_CENTERS <= 12500)
    x, y = np.log2(BAND_CENTERS[sel]), lev[sel]
    dev = y - np.polyval(np.polyfit(x, y, 1), x)
    c = BAND_CENTERS[sel]
    hot = (c >= 2500) & (c <= 10000)
    i = int(np.argmax(np.where(hot, dev, -99)))
    return float(c[i]), float(dev[i])


def _spikes(t, lo, hi):
    """How far the band's loud frames jump over its typical level (p99 - p50, dB)."""
    from .analysis import BAND_CENTERS
    act = t.frame_active[:t.band_db.shape[1]]
    sel = (BAND_CENTERS >= lo) & (BAND_CENTERS <= hi)
    e = 10 * np.log10((10 ** (t.band_db[sel][:, act] / 10)).sum(axis=0) + 1e-20)
    return float(np.percentile(e, 99) - np.percentile(e, 50)) if e.size else 0.0


def plan(t, r, ds, bpm, note_ms, clamp, fmt_hz):
    """Fill the track's plan with the repair moves. Returns the parallel Compressor settings (or None)."""
    spec = DRUM_STYLES[ds]
    tgt = np.array(spec["curve"])
    oc = _octaves(t)
    d = oc - tgt                                  # + = more than a finished drum bus in this style
    r["repair"] = dict(style=ds, measured=[round(float(v), 1) for v in oc], target=list(spec["curve"]))
    why0 = f"Drum mix repair ({ds}: {spec['what']})"

    def cut(v, k=0.7):
        return -round(clamp(v * k, 1.0, 3.0), 1)

    # lows: the 808/kick level is musical, so only trim or lift clear excess
    if abs(d[0]) > 2.0:
        g = cut(d[0] - 1.0, 0.6) if d[0] > 0 else round(clamp((-d[0] - 1.0) * 0.6, 1.0, 2.5), 1)
        r["eq_candidates"].append(dict(freq=70, gain=g, q=0.7, shelf=True, prio=82,
                                       why=f"{why0}: sub {d[0]:+.1f} dB vs the target at 63 Hz"))
    if d[1] > 2.0:
        r["eq_candidates"].append(dict(freq=125, gain=cut(d[1] - 1.0), q=1.0, prio=81,
                                       why=f"{why0}: boom {d[1]:+.1f} dB at 125 Hz"))
    mud = max(d[2], d[3])
    if mud > 1.5:
        f = 250 if d[2] >= d[3] else 450
        r["eq_candidates"].append(dict(freq=f, gain=cut(mud - 0.5), q=1.0, prio=80,
                                       why=f"{why0}: boxy/muddy {mud:+.1f} dB around {fmt_hz(f)}"))
    if d[5] < -2.0 and d[4] > -1.0:
        r["eq_candidates"].append(dict(freq=1600, gain=round(clamp((-d[5] - 1.0) * 0.5, 0.5, 1.5), 1), q=1.0,
                                       prio=60, why=f"{why0}: a little snare/clap body - 2 kHz {d[5]:+.1f} dB"))
    top = (d[6] + d[7]) / 2
    bf, bump = _harsh_bump(t)
    cliff = d[8] - d[7] < -6.0                    # nothing up top (generated or lossy audio): don't brighten it
    if top > 1.5:
        r["eq_candidates"].append(dict(freq=5000, gain=cut(top - 0.5, 0.6), q=0.7, prio=84,
                                       why=f"{why0}: harsh top - 4-8 kHz {top:+.1f} dB over the target"))
    if bump >= 2.0:
        r["eq_candidates"].append(dict(freq=bf, gain=cut(bump, 0.7), q=1.4, prio=85,
                                       why=f"{why0}: harsh bump at {fmt_hz(bf)} ({bump:+.1f} dB above the kit's own slope)"))
    if top < -2.0 and not cliff:
        r["eq_candidates"].append(dict(freq=10000, gain=round(clamp((-top - 1.0) * 0.5, 1.0, 2.5), 1), q=0.7,
                                       shelf=True, prio=60, why=f"{why0}: dull top - 4-8 kHz {top:+.1f} dB"))
    if cliff:
        r["notes"].append("Drum mix repair: almost nothing above 10 kHz (typical of generated or lossy audio) - "
                          "no air lift, it would only raise hiss")
    # spiky top: hats and claps snapping out further than the body of the kit does
    sp_top, sp_body = _spikes(t, 2500, 10000), _spikes(t, 125, 1000)
    if sp_top - sp_body >= 3.0 or sp_top >= 18.0:
        f = bf if bump >= 1.0 else 7000.0
        rng = -round(clamp((sp_top - sp_body) * 0.5, 3.0, 5.0), 1)
        r["dynamic_eq"].append(dict(freq=f, range_db=rng, q=1.5, key="self",
                                    why=f"{why0}: spiky top - hats and claps jump {sp_top:.0f} dB at {fmt_hz(f)} vs "
                                        f"{sp_body:.0f} dB for the body; dips only on the spikes"))
    # glue in the Fat Channel
    if spec["glue"]:
        ratio = spec["glue"]
        gr = 2.0
        thr = clamp(t.m["level_p98"] - gr / (1 - 1 / ratio), -50, -2)
        rel = clamp(note_ms(bpm, 0.5), 80, 400) if bpm else 150
        r["fat"]["comp"] = dict(threshold=round(thr, 1), ratio=ratio, attack=0.03, release=round(rel / 1000, 3),
                                gain=1.0, gr=gr, squeezed=False)
        r["stages"].append(dict(stage="Comp 1", plugin="Fat Channel Compressor",
                                setting=f"Threshold {thr:.1f} dB, {ratio}:1, attack 30 ms, release {rel:.0f} ms, gain +1 dB",
                                why=f"{why0}: glue, about 2 dB on the loudest hits; the slow attack keeps the punch"))
    else:
        r["stages"].append(dict(stage="Comp 1", plugin="-", setting="Off", why=f"{why0}: no glue - the dynamics are the sound"))
    if not spec["mix"]:
        return None
    rel = clamp(note_ms(bpm, 0.25), 60, 200) if bpm else 100
    c = dict(threshold=round(clamp(t.m["level_p90"] - 14, -50, -6), 1), ratio=6.0, knee=3.0, attack_ms=3.0,
             release_ms=round(rel), makeup=4.0, mix=spec["mix"], lookahead=False)
    return ("Compressor (parallel)",
            f"Threshold {c['threshold']} dB, 6:1, attack 3 ms, release {c['release_ms']:.0f} ms, makeup +4 dB, "
            f"Mix {spec['mix'] * 100:.0f}% - about 8-10 dB of gain reduction on the crushed copy, blended under the "
            f"dry kit for weight without losing the hits", c)
