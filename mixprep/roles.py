"""Track roles: guessed from descriptive file names, each with mixing defaults.

priority: higher wins a frequency conflict (the lower-priority track yields).
level:    starting loudness relative to the lead vocal, in LU (before settings).
hpf:      (min, max) high-pass range in Hz; the analysis picks inside it.
pan:      'center', 'side', 'wide' or 'free'.
bus:      suggested bus/subgroup.
"""
import re

ROLES = {
    "lead_vocal":   dict(label="Lead vocal", priority=100, level=0.0, hpf=(90, 150), pan="center", bus="Lead Vocal",
                         family="vocal", transient=False, reverb=1.0, delay=1.0, mod=None),
    "bgv":          dict(label="Backing vocal", priority=60, level=-7.0, hpf=(140, 250), pan="side", bus="Backing Vocals",
                         family="vocal", transient=False, reverb=1.2, delay=0.6, mod=None),
    "kick":         dict(label="Kick", priority=90, level=-8.0, hpf=(25, 40), pan="center", bus="Drums",
                         family="drums", transient=True, reverb=0.1, delay=0.0, mod=None),
    "snare":        dict(label="Snare", priority=85, level=-3.0, hpf=(100, 160), pan="center", bus="Drums",
                         family="drums", transient=True, reverb=0.8, delay=0.0, mod=None),
    "hats":         dict(label="Hi-hat", priority=40, level=-14.0, hpf=(300, 600), pan="side", bus="Drums",
                         family="drums", transient=True, reverb=0.2, delay=0.0, mod=None),
    "toms":         dict(label="Toms", priority=55, level=-9.0, hpf=(50, 100), pan="side", bus="Drums",
                         family="drums", transient=True, reverb=0.6, delay=0.0, mod=None),
    "overheads":    dict(label="Overheads", priority=50, level=-10.0, hpf=(150, 350), pan="wide", bus="Drums",
                         family="drums", transient=True, reverb=0.4, delay=0.0, mod=None),
    "room":         dict(label="Drum room", priority=30, level=-18.0, hpf=(100, 200), pan="wide", bus="Drums",
                         family="drums", transient=True, reverb=0.0, delay=0.0, mod=None),
    "drums":        dict(label="Drum mix/bus", priority=85, level=-4.0, hpf=(25, 40), pan="center", bus="Drums",
                         family="drums", transient=True, reverb=0.3, delay=0.0, mod=None),
    "shaker":       dict(label="Shaker", priority=33, level=-15.0, hpf=(300, 600), pan="side", bus="Percussion",
                         family="drums", transient=True, reverb=0.5, delay=0.2, mod=None),
    "tambourine":   dict(label="Tambourine", priority=34, level=-15.0, hpf=(300, 600), pan="side", bus="Percussion",
                         family="drums", transient=True, reverb=0.6, delay=0.2, mod=None),
    "percussion":   dict(label="Percussion", priority=35, level=-14.0, hpf=(200, 500), pan="side", bus="Percussion",
                         family="drums", transient=True, reverb=0.6, delay=0.2, mod=None),
    "bass":         dict(label="Bass", priority=88, level=-4.5, hpf=(30, 45), pan="center", bus="Bass",
                         family="bass", transient=False, reverb=0.0, delay=0.0, mod=None),
    "acoustic":     dict(label="Acoustic guitar", priority=70, level=-6.0, hpf=(100, 180), pan="side", bus="Acoustic Gtrs",
                         family="guitar", transient=True, reverb=0.7, delay=0.3, mod=None),
    "electric":     dict(label="Electric guitar", priority=66, level=-4.0, hpf=(100, 160), pan="side", bus="Electric Gtrs",
                         family="guitar", transient=False, reverb=0.7, delay=0.6, mod="chorus"),
    "lead_guitar":  dict(label="Lead guitar", priority=75, level=-6.0, hpf=(110, 180), pan="free", bus="Electric Gtrs",
                         family="guitar", transient=False, reverb=0.9, delay=1.2, mod=None),
    "mandolin":     dict(label="Mandolin", priority=58, level=-9.0, hpf=(200, 320), pan="side", bus="Acoustic Gtrs",
                         family="string", transient=True, reverb=0.8, delay=0.5, mod=None),
    "banjo":        dict(label="Banjo", priority=58, level=-9.0, hpf=(180, 300), pan="side", bus="Acoustic Gtrs",
                         family="string", transient=True, reverb=0.6, delay=0.3, mod=None),
    "steel":        dict(label="Lap/pedal steel", priority=65, level=-8.0, hpf=(140, 220), pan="free", bus="Electric Gtrs",
                         family="string", transient=False, reverb=1.1, delay=1.2, mod=None),
    "dobro":        dict(label="Dobro/resonator", priority=62, level=-8.5, hpf=(140, 220), pan="free", bus="Acoustic Gtrs",
                         family="string", transient=True, reverb=0.9, delay=0.8, mod=None),
    "fiddle":       dict(label="Fiddle", priority=63, level=-8.5, hpf=(200, 280), pan="free", bus="Acoustic Gtrs",
                         family="string", transient=False, reverb=1.0, delay=0.6, mod=None),
    "harmonica":    dict(label="Harmonica", priority=62, level=-9.0, hpf=(200, 300), pan="free", bus="Keys",
                         family="lead", transient=False, reverb=0.9, delay=0.6, mod=None),
    "piano":        dict(label="Piano", priority=60, level=-8.0, hpf=(70, 140), pan="wide", bus="Keys",
                         family="keys", transient=True, reverb=0.9, delay=0.5, mod=None),
    "organ":        dict(label="Organ", priority=45, level=-9.0, hpf=(90, 160), pan="wide", bus="Pads/Organ",
                         family="keys", transient=False, reverb=0.6, delay=0.0, mod="rotary"),
    "pad":          dict(label="Pad/synth", priority=35, level=-13.0, hpf=(150, 260), pan="wide", bus="Pads/Organ",
                         family="keys", transient=False, reverb=1.2, delay=0.4, mod="ensemble"),
    "strings":      dict(label="Strings", priority=45, level=-11.0, hpf=(90, 180), pan="wide", bus="Pads/Organ",
                         family="keys", transient=False, reverb=1.2, delay=0.0, mod=None),
    "choir":        dict(label="Choir", priority=40, level=-12.0, hpf=(150, 250), pan="wide", bus="Pads/Organ",
                         family="vocal", transient=False, reverb=1.3, delay=0.0, mod=None),
    "other":        dict(label="Other", priority=50, level=-9.0, hpf=(100, 180), pan="free", bus="Aux",
                         family="other", transient=False, reverb=0.8, delay=0.5, mod=None),
}

# Ordered patterns: the first match wins, so specific ones come first.
_PATTERNS = [
    ("bgv", r"\b(bgv|bv|bvs|bgvs|backing|backup|bkg|harm|harms|harmon(y|ies)|hrm|hamony|double|dbl|dbls|stack|stacks|ooh|oohs|aah|aahs|gang)\b"),
    ("lead_vocal", r"\b(lead ?vo(x|c|cal)|ld ?vox|main ?vox|vox|vocal|vocals|vo|vc)\b"),
    ("choir", r"\b(choir|chorale|satb)\b"),
    ("kick", r"\b(kick|kik|bd|bass ?drum|sub ?kick|subkick|kick ?\w*)\b"),
    ("snare", r"\b(snare|snr|sn)\b"),
    ("hats", r"\b(hat|hats|hh|hihat|hi ?hat)\b"),
    ("toms", r"\b(tom|toms|floor ?tom|rack ?tom)\b"),
    ("overheads", r"\b(oh|ohs|overhead|overheads|cymbals?)\b"),
    ("room", r"\b(room|amb|ambience)\b"),
    ("shaker", r"\b(shaker|shakers|shkr|egg)\b"),
    ("tambourine", r"\b(tamb|tambo|tambourine|tamborine|jingle)\b"),
    ("percussion", r"\b(perc|percussion|conga|bongo|cajon|clap|claps|cowbell|glock|glockenspiel|vibes|bells|chimes|swell|cymbal ?swell)\b"),
    ("drums", r"\b(drums?|kit|ezd|ezdrummer|drum ?bus)\b"),
    ("bass", r"\b(bass|bs|upright|db)\b"),
    ("mandolin", r"\b(mando|mandolin)\b"),
    ("banjo", r"\b(banjo|bjo)\b"),
    ("dobro", r"\b(dobro|reso|resonator)\b"),
    ("steel", r"\b(steel|lap ?steel|pedal ?steel|psg|lap)\b"),
    ("fiddle", r"\b(fiddle|violin)\b"),
    ("harmonica", r"\b(harp|harmonica)\b"),
    ("acoustic", r"\b(ag|ags|ac|acc|acou|acoustic|acgtr|ac ?gtr|ac ?guitar|aco|12 ?string|nashville)\b"),
    ("lead_guitar", r"\b(lead ?g(tr|uitar)?|ld ?gtr|solo|lead)\b"),
    ("electric", r"\b(eg|egs|elec|electric|egtr|e ?gtr|gtr|guitar|tele|strat|rhythm|rhy|crunch|clean)\b"),
    ("organ", r"\b(organ|b3|b ?3x|hammond|leslie)\b"),
    ("piano", r"\b(piano|pno|keys|rhodes|wurli|grand|ep)\b"),
    ("strings", r"\b(strings?|str|cello|viola|violins|orch)\b"),
    ("pad", r"\b(pad|pads|synth|syn|ambient|atmos|mellotron|melotron|mellloton|mellltron|melllotron|tron|mello|mell+o?tron)\b"),
    ("room", r"\b(fat|trash|crush|smash|squash|stairwell|hall|parallel|drum ?verb)\b"),
]


def _clean(name):
    base = re.sub(r"\.[A-Za-z0-9]+$", "", name).lower()
    base = re.sub(r"[_\-\.\(\)\[\]]+", " ", base)
    base = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", base)
    return " " + base + " "


def guess_role(filename):
    text = _clean(filename)
    for role, pat in _PATTERNS:
        if re.search(pat, text):
            return role
    return "other"


def resolve_leads(names, roles):
    """Only one lead vocal: if several tracks look like the lead, keep the plainest name as lead
    (e.g. 'VOX' over 'VOX harm L', 'VOX 2') and make the rest backing vocals."""
    idx = [i for i, r in enumerate(roles) if r == "lead_vocal"]
    if len(idx) <= 1:
        return roles
    keep = min(idx, key=lambda i: (len(_clean(names[i]).split()), len(names[i])))
    return [("bgv" if (i in idx and i != keep) else r) for i, r in enumerate(roles)]


def side_hint(filename):
    """'L', 'R', 'C' or None from names like 'Acoustic L', 'AcGtr_Right', 'Tambo C'."""
    text = _clean(filename)
    if re.search(r"\b(c|ctr|center|centre|mid)\b", text):
        return "C"
    if re.search(r"\b(l|lt|lft|left)\b", text):
        return "L"
    if re.search(r"\b(r|rt|rgt|right)\b", text):
        return "R"
    return None


ROLE_CHOICES = [(k, v["label"]) for k, v in ROLES.items()]
LABEL_TO_ROLE = {v["label"]: k for k, v in ROLES.items()}

# Words that mark one mic of a multi-mic source. (primary, secondary) pairs.
PAIR_WORDS = [
    ({"in", "inside", "i"}, {"out", "outside", "o", "sub"}),
    ({"top", "t", "up", "upper"}, {"bottom", "bot", "btm", "b", "under", "low"}),
    ({"di", "direct", "line"}, {"amp", "cab", "mic", "room", "spk"}),
    ({"close", "near"}, {"far", "amb"}),
]
MULTI_MIC_ROLES = {"kick", "snare", "bass", "electric", "lead_guitar", "acoustic", "steel", "dobro", "piano"}


def pair_word(filename):
    """Return ('primary'|'secondary', base text) if the name carries a multi-mic word."""
    words = _clean(filename).split()
    for i, w in enumerate(words):
        for prim, sec in PAIR_WORDS:
            if w in prim or w in sec:
                base = " ".join(words[:i] + words[i + 1:])
                return ("primary" if w in prim else "secondary"), base
    return None, " ".join(words)
