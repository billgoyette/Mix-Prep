"""Era 'vibes': a tonal target, the era's ambience (what the two reverbs and two delays sound like), and the
other settings that usually go with it.

The curves are octave balance relative to 1 kHz (63 Hz ... 16 kHz), the same measure as the other mix styles.
They are built from the era's character (tape and tube roll-off, how much low end vinyl and radio allowed, how
bright the cymbals and plates were) rather than measured from records - for a specific sound, pick a reference
track instead.

Ambience:  reverbs  (use, Mixverb size 0-1, damping 0-1, pre-delay ms)
           delays   (use, time in beats or ms, feedback %, low cut Hz, high cut Hz)
"""

VIBES = {
    "50s (mono, tape, echo chamber)": dict(
        curve=[0.0, 3.0, 3.5, 2.5, 0.0, -2.5, -6.0, -11.0, -18.0],
        reverb_a=("echo chamber", 0.38, 0.55, 0),
        reverb_b=("small studio room", 0.20, 0.60, 0),
        delay_a=("tape slapback", "120ms", 12, 300, 3000),
        delay_b=("tape echo, 1/4 note", 1.0, 22, 300, 3000),
        suggest=dict(panning="Narrow", space="Room", delay="Slapback", dynamics="Natural", vocal="Upfront"),
        note="Narrow (near-mono) stage, tape slap on the vocal, dark echo chamber, no deep lows or air"),
    "60s (Motown / Beatles, plate and chamber)": dict(
        curve=[2.0, 4.0, 4.0, 3.0, 0.0, -1.5, -4.5, -9.0, -15.0],
        reverb_a=("EMT plate", 0.55, 0.30, 20),
        reverb_b=("echo chamber", 0.45, 0.45, 10),
        delay_a=("tape slapback", "110ms", 10, 300, 3500),
        delay_b=("tape echo, 1/4 note", 1.0, 20, 300, 3500),
        suggest=dict(panning="LCR", space="Room", delay="Slapback", dynamics="Balanced", vocal="Upfront"),
        note="Hard-panned LCR picture, bright plate on the vocal, chamber on the band, mid-forward tape tone"),
    "70s (Eagles / Jackson Browne, warm and smooth)": dict(
        curve=[4.0, 5.0, 4.5, 2.5, 0.0, -2.0, -4.5, -7.5, -12.5],
        reverb_a=("warm plate", 0.50, 0.40, 30),
        reverb_b=("smooth hall", 0.65, 0.50, 15),
        delay_a=("1/4 note, dark", 1.0, 20, 250, 4000),
        delay_b=("dotted 1/8, dark", 0.75, 15, 300, 3500),
        suggest=dict(panning="Natural stage", space="Room", delay="Rhythmic", dynamics="Balanced", vocal="Upfront"),
        note="Warm, full low mids, silky top; plate on the voices with a long pre-delay, smooth dark hall behind"),
    "80s (big, bright, gated)": dict(
        curve=[5.5, 4.5, 2.5, 1.0, 0.0, -0.5, -2.0, -4.0, -7.5],
        reverb_a=("bright plate", 0.70, 0.15, 40),
        reverb_b=("big hall", 0.85, 0.20, 20),
        delay_a=("dotted 1/8", 0.75, 30, 300, 6000),
        delay_b=("1/4 note, wide", 1.0, 35, 300, 6000),
        suggest=dict(panning="Wide", space="Big", delay="Ambient", dynamics="Controlled", vocal="Upfront"),
        note="Bright and wide, big halls and long bright plates, ambient delays"),
    "90s Grunge (Nirvana / Pearl Jam, raw rooms)": dict(
        curve=[5.0, 5.5, 4.5, 3.0, 0.0, -0.5, -2.5, -6.0, -11.0],
        reverb_a=("short plate", 0.35, 0.35, 10),
        reverb_b=("live room", 0.25, 0.40, 5),
        delay_a=("short slap", "90ms", 5, 300, 4000),
        delay_b=("1/4 note", 1.0, 15, 300, 4000),
        suggest=dict(panning="LCR", space="Room", delay="Minimal", dynamics="Punchy", vocal="Blended"),
        note="Big low-mid guitars, punchy drums in a real room, vocal sitting in the band, little obvious reverb"),
    "90s Alt Rock (Counting Crows, organic)": dict(
        curve=[4.0, 4.5, 3.5, 2.0, 0.0, -1.5, -3.5, -6.5, -11.0],
        reverb_a=("natural plate", 0.45, 0.30, 20),
        reverb_b=("wood room", 0.40, 0.40, 10),
        delay_a=("1/4 note, subtle", 1.0, 18, 250, 4500),
        delay_b=("dotted 1/8, subtle", 0.75, 15, 300, 4000),
        suggest=dict(panning="Natural stage", space="Room", delay="Minimal", dynamics="Natural", vocal="Upfront"),
        note="Organic band in a warm room, piano and acoustics forward, natural plate on the vocal"),
}
