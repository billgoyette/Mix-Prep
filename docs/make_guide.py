from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
                                ListFlowable, ListItem, KeepTogether, CondPageBreak)

import os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Mix-Prep-User-Guide.pdf")
VERSION = "0.28"
ACC = colors.HexColor("#2f6f9f")
MUT = colors.HexColor("#6b6b70")
LINE = colors.HexColor("#d9d6cf")
TINT = colors.HexColor("#f3f1ec")

ss = getSampleStyleSheet()
body = ParagraphStyle("body", parent=ss["Normal"], fontName="Helvetica", fontSize=11, leading=15, spaceAfter=6)
small = ParagraphStyle("small", parent=body, fontSize=9.5, leading=12.5, textColor=MUT)
cell = ParagraphStyle("cell", parent=body, fontSize=10, leading=13, spaceAfter=0)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold")
h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=18, leading=22, spaceBefore=6,
                    spaceAfter=10, textColor=ACC, keepWithNext=1)
h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=13, leading=17, spaceBefore=10,
                    spaceAfter=4, keepWithNext=1)
title = ParagraphStyle("title", parent=body, fontName="Helvetica-Bold", fontSize=30, leading=36, textColor=ACC)
sub = ParagraphStyle("sub", parent=body, fontSize=14, leading=19, textColor=MUT)
note = ParagraphStyle("note", parent=body, fontSize=10.5, leading=14, backColor=TINT, borderPadding=(6, 8, 6, 8),
                      spaceBefore=6, spaceAfter=10)

S = []


def P(t, st=body):
    if st is h1:
        S.append(CondPageBreak(2.2 * inch))     # no section heading stranded at the foot of a page
    elif st is h2:
        S.append(CondPageBreak(1.3 * inch))
    S.append(Paragraph(t, st))


def bullets(items, numbered=False):
    S.append(ListFlowable([ListItem(Paragraph(i, body), leftIndent=14) for i in items],
                          bulletType="1" if numbered else "bullet", start="1" if numbered else None,
                          bulletFontSize=10 if numbered else 8, leftIndent=16, spaceAfter=6))


def table(rows, widths, head=True):
    data = [[Paragraph(c, cellb if (head and r == 0) or j == 0 else cell) for j, c in enumerate(row)]
            for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * inch for w in widths], repeatRows=1 if head else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
    if head:
        style += [("BACKGROUND", (0, 0), (-1, 0), TINT)]
    t.setStyle(TableStyle(style))
    S.append(t)
    S.append(Spacer(1, 8))


def footer(c, doc):
    c.saveState()
    c.setFont("Helvetica", 8.5)
    c.setFillColor(MUT)
    c.drawString(0.9 * inch, 0.55 * inch, f"Mix Prep {VERSION} User Guide")
    c.drawRightString(7.6 * inch, 0.55 * inch, str(doc.page))
    c.restoreState()


# ---------------- cover ----------------
S.append(Spacer(1, 2.2 * inch))
P("Mix Prep", title)
P("User Guide", sub)
S.append(Spacer(1, 0.3 * inch))
P(f"Version {VERSION} for Windows and Fender Studio Pro", body)
P("A starting-point mix from your stems: analysis, a mix script, Studio Pro presets, "
  "and a ready-to-open copy of your song with everything dialed in.", body)
S.append(PageBreak())

# ---------------- 1 ----------------
P("1. What Mix Prep does", h1)
P("Mix Prep listens to every track of a song, compares each one against all the others, and builds a "
  "starting-point mix the way an engineer would set up a first pass: high-pass filters, compression, "
  "EQ, de-essing, sidechain ducking, pans, fader levels, reverb and delay sends, and a gentle glue "
  "compressor, tone EQ and limiter on the Main bus.")
P("It does three things with the result:")
bullets([
    "<b>Writes a mix script</b> (HTML report and text version) that explains every move and why.",
    "<b>Writes Studio Pro presets</b> for the stock Fat Channel, Pro EQ and Compressor on each track.",
    "<b>Writes a copy of your song</b> (if you give it a .song file) with the presets loaded, faders, pans, "
    "polarity, track delays, sidechains and FX sends already set. Your original song is never changed.",
])
P("Everything it does is meant to be adjusted by ear. It gets you to a balanced, organized first pass "
  "quickly so your time goes into the creative decisions.", note)

P("2. Before you start", h1)
P("Stems", h2)
bullets([
    "Mix-ready audio files (WAV, AIFF or FLAC), one per track, all starting at the same point in the song.",
    "No processing printed on them that you don't want kept (Mix Prep adds its own compression and EQ).",
    "Clear names help: <i>Kick In</i>, <i>Snare Top</i>, <i>Lead Vox</i>, <i>BGV 1</i>, <i>AG L</i>. "
    "Mix Prep guesses roles from names first and from the sound second.",
])
P("The Studio Pro template song", h2)
P("To have Mix Prep write the song for you, set up a template song once and reuse it:")
table([
    ["Where", "Insert / create"],
    ["Every audio track", "Fat Channel, then Pro EQ, then Compressor (in that order)"],
    ["FX channels", "Four FX channels named <b>ReverbA</b>, <b>ReverbB</b> (Mixverb on each) and "
                    "<b>DelayA</b>, <b>DelayB</b> (Beat Delay on each)"],
    ["Main", "Compressor, then Pro EQ, then Limiter"],
], [1.6, 5.0])
P("Import your stems into the template, save the song, and point Mix Prep at that .song file. "
  "Mix Prep finds the stems in the song's Media folder by itself. If a plug-in is missing on a channel, "
  "Mix Prep still writes the preset files and the report tells you what to add.", small)

# ---------------- 3 ----------------
P("3. Quick start", h1)
bullets([
    "Download <b>MixPrep.exe</b> from the latest release on GitHub and run it. No install is needed. "
    "If Windows SmartScreen warns you, click <i>More info</i>, then <i>Run anyway</i> "
    "(the app isn't code-signed).",
    "Next to <b>Studio Pro song</b>, click <b>Browse</b> and pick your .song file (its Media folder is found "
    "for you), or next to <b>Stems folder</b> pick a folder of stems.",
    "Choose the <b>Musical style</b> and the other settings (section 4).",
    "Check the <b>track list</b>: role, pan and depth for each file. Fix anything marked "
    "<i>by sound - check</i>. Untick any file you want left out.",
    "Click <b>Analyze and write script</b>. A 39-track song takes a few minutes.",
    "The report opens in your browser. Open <b>&lt;song&gt; (Mix Prep).song</b> in Studio Pro and listen.",
    "Adjust by ear, export, and compare. Re-run any time: your choices are remembered.",
], numbered=True)


# ---------------- 4 ----------------
P("4. Settings", h1)
P("Every setting changes how hard and in what direction Mix Prep pushes. The defaults are safe "
  "for most songs.")
table([
    ["Setting", "Choices", "What it changes"],
    ["Musical style", "Country, Folk, Alt Folk, Americana, Praise &amp; Worship, Pop, Indie Pop, Rock, Ballad",
     "Overall approach: compression character, which tonal target Auto picks, default pans and places."],
    ["Dynamics", "Light, Natural, Balanced, Controlled, Punchy",
     "How much compression. A part is compressed only when its level actually moves around (lead vocal and "
     "bass always, to hold them steady against the band); a part that is barely uneven gets only a light "
     "touch. Light is the gentlest (about 1.5 dB on the parts that need it, no second compressor, lighter Main glue - compression adds up across tracks and the bus); Natural is next, Controlled holds levels tighter, Punchy uses slower attacks so hits "
     "come through."],
    ["Feel", "Laid-back, Steady, Driving", "Compressor and delay timing (releases follow the tempo)."],
    ["Vocal position", "Upfront, Balanced, Blended",
     "Lead vocal level and presence against the band. Blended also skips the complementary EQ that "
     "clears space for the vocal."],
    ["Panning strategy", "Natural stage, Wide, LCR, Narrow",
     "Default pans for every slider you haven't touched. Pairs spread evenly (vocal stacks about "
     "L50/R50, guitars L100/R100 on Natural)."],
    ["Depth / ambience", "Dry, Intimate, Room, Spacious, Big", "Reverb amount, size and pre-delay."],
    ["Delay use", "Minimal, Slapback, Rhythmic, Ambient", "Delay times and send levels."],
    ["Mix style (tonal target)", "Auto, Modern Nashville, Modern Pop, Natural / Americana, Classic (70s/80s), "
     "Worship, Indie Pop, Folk, Modern Alt Folk",
     "The overall frequency balance the mix aims for. Auto picks one from the Musical style; the "
     "<i>target:</i> label shows which one will be used."],
    ["Volume automation", "Off, Gentle, Normal, Strong",
     "How much volume-lane automation is written (section 7). The three layer switches below it turn rides, "
     "fills and section shape on or off."],
    ["Drum tracks", "Auto-detect, Raw (multitrack), Already processed",
     "Already-processed drums (a printed drum mix, or close mics that arrive compressed or limited) get a light "
     "touch: level, pan, sends and a subsonic low cut only - no gate, compression, EQ fixes or cuts. Auto-detect "
     "treats a stereo drum mix, and any drum track peaking near 0 dBFS with less than 12 dB between peak and "
     "average, as processed."],
    ["Pre-processed tracks", "Raw, Played parts pre-processed, All pre-processed",
     "Sets the Pre-processed box in the track list for you. Played parts = vocals, guitars, mandolin, banjo, "
     "fiddle, harmonica, hand percussion (outboard at tracking); All = also VST instruments that come with their "
     "own compression and EQ. Tick or untick any track after."],
    ["EQ amount", "0-150 %", "How hard the per-track EQ works: the sound-shaping and clash moves, and each "
     "track's share of the tone balance (the gentle Main EQ takes what the tracks leave). Match the target "
     "still sets how close the whole mix goes to the target."],
    ["Compression amount", "0-150 %", "Scales every track compressor's gain reduction; at 50 % or less the "
     "second compressors are left out. The Main glue compressor isn't affected."],
    ["Main bus", "Compressor (glue), Tone EQ: on/off",
     "The Limiter is set to threshold -1 dB so it only catches stray peaks. Untick to leave that Main insert as you have it. With the Compressor off and Master for streaming on, "
     "it is set to 1:1 - no compression, only the gain into the limiter. With Tone EQ off, the tracks alone "
     "carry the tonal match."],
    ["Reference track", "Any finished song (WAV, MP3, FLAC)", "Optional. Its measured tone replaces the Mix style "
     "target (see Reference track below)."],
    ["Master for streaming", "Off, -14 LUFS (Spotify, YouTube, Amazon), -16 LUFS (Apple Music), -11 LUFS (loud), "
     "Match the reference track",
     "Off leaves the Main chain for a mastering stage. A target sets the Main chain for that loudness "
     "(see Master for streaming below)."],
    ["Tempo (BPM)", "Number, or blank", "Leave blank to detect it. Entering it makes delay and release "
     "times exact."],
], [1.35, 2.25, 3.0])
P("Match the target (0-100 %)", h2)
P("Sets how hard the tone moves push toward the Mix style curve.")
bullets([
    "<b>100%</b>: all the way to the target.",
    "<b>50%</b>: halfway from the mix as it stands toward the target.",
    "<b>0%</b>: leaves the overall tone alone; problem fixes (mud, ringing, harshness) still happen.",
])
P("Busy arrangements (many guitars, keys, strings, big vocal stacks) usually sit a little darker and "
  "fuller than a style average. 60-80% is a good place to start for those.", note)
P("Era vibes", h2)
P("The Mix style list also has era vibes. Picking one sets both the tonal target and the ambience - the two "
  "reverbs and two delays are set to that era's sound - and shows a <b>Use this vibe's settings</b> button that "
  "also sets panning, space, delay style, dynamics and vocal placement to match:")
bullets([
    "<b>50s</b> (mono, tape, echo chamber): near-mono stage, tape slapback, dark echo chamber, no deep lows or air.",
    "<b>60s</b> (Motown / Beatles): LCR panning, bright EMT plate on the vocal, echo chamber on the band, tape slap.",
    "<b>70s</b> (Eagles / Jackson Browne): warm and smooth, plate with a long pre-delay, dark hall, dark delays.",
    "<b>80s</b> (big, bright, gated): wide, bright plate and big hall, ambient dotted-1/8 delays.",
    "<b>90s Grunge</b> (Nirvana / Pearl Jam): big low-mid guitars, punchy drums in a live room, little obvious reverb.",
    "<b>90s Alt Rock</b> (Counting Crows): organic band in a warm wood room, natural plate on the vocal.",
])
P("The vibe curves come from each era's character (tape and tube roll-off, plates and chambers), not from "
  "measuring particular records. For a specific record's sound, use a Reference track.", note)
P("Reference track", h2)
P("Pick a finished song whose sound you want to aim for, ideally one in the same style and arrangement size. "
  "Mix Prep measures its frequency balance octave by octave (relative to 1 kHz, skipping quiet intros and "
  "breaks) and uses that curve as the target in place of the Mix style; the <i>target:</i> label shows the "
  "reference's name. Clear the box to go back to the Mix style.")
bullets([
    "<b>Match the target</b> still sets how far the mix moves toward it.",
    "With <b>Master for streaming</b> set to <i>Match the reference track</i>, the master aims at the "
    "reference's loudness too (held between -20 and -7 LUFS).",
    "MP3 references cut off around 16 kHz, so the top octave follows the octave below instead of copying the "
    "cut-off.",
    "A reference is mastered and your mix may not be yet, but tone carries over well; only loudness differs.",
])
P("Dialing it in", h2)
P("Mix Prep is meant to be run, listened to, adjusted and run again. A good order: set the track roles, Depth, "
  "Protect and Pre-processed boxes first; then run and listen. Too squeezed - lower Compression amount (or tick "
  "Pre-processed on the parts that came in compressed). Too processed or thin - lower EQ amount. Tone too far "
  "from where you want it - change Match the target or the Mix style / reference. Repeat until it is close, "
  "then finish by hand.")
P("Hide settings and Hide tracks", h2)
P("On a smaller screen, click <b>Hide settings</b> above the settings to fold them away and give the track "
  "list the room; a one-line summary of the main settings stays in view. <b>Hide tracks</b> folds the track list "
  "away the same way. Click again to bring either back. Mix Prep remembers which way you left them.")
P("More specific roles", h2)
P("Besides the basic roles, the Role menu has more specific kinds of parts. Each follows its basic role's "
  "rules and changes only what differs:")
bullets([
    "Drums: <b>Drum kit (stereo mix)</b>, or the pieces - Kick, Snare, Toms, Hi-hat, <b>Cymbals (close mics)</b>, "
    "Overheads, Drum room; Percussion, <b>Percussion loop</b>, Shaker, Tambourine, <b>Claps / snaps</b>.",
    "Bass: Bass, <b>Upright / acoustic bass</b>, <b>Synth bass / 808</b>.",
    "Guitars: Acoustic, <b>strummed</b> or <b>fingerpicked</b>; Electric, <b>clean</b> or <b>distorted</b>; Lead guitar.",
    "Keys and more: Piano, <b>Electric piano (Rhodes/Wurli)</b>, Organ, <b>Accordion</b>, Pad/synth, "
    "<b>Synth lead</b>, Strings, <b>Solo strings</b>, <b>Brass / horns</b>, <b>Woodwinds</b>, <b>Sax</b>, "
    "<b>FX / risers / swells</b>.",
    "Distorted electric, synth bass, synth lead and percussion loops are treated as pre-processed "
    "automatically - they are squeezed by nature.",
])
P("Normalize tracks (before analysis, one time)", h2)
P("Stems arrive at all sorts of levels. A loop exported at -50 LUFS needs a huge fader boost, which puts its "
  "fader far out of the normal range and makes its plug-ins work on a tiny signal. Normalizing brings every "
  "WAV to one nominal level first; the mix logic is the same after it.")
bullets([
    "<b>-24 dBFS RMS</b>: the level while the part is playing (silence and the gaps between hits are left out) "
    "goes to -24 dBFS. The usual choice.",
    "<b>-6 dBFS peak</b>: the highest sample goes to -6 dBFS.",
    "Either way no file's peak is raised past -1 dBFS, so nothing clips; the report notes any file held back "
    "by its peaks.",
    "The files are rewritten in place with the same bit depth, sample rate and metadata. The first time a file "
    "changes, its original is copied to <b>Mix Prep\\Originals</b>; <b>Restore originals</b> puts them back.",
    "Files already within 0.5 dB of the level are left alone, so running it again changes nothing.",
])
P("Close the song in Studio Pro before normalizing. The original song uses the same Media files, so it plays "
  "the new levels too.", note)
P("Mix level and headroom", h2)
P("After the balance is set, Mix Prep drops (or raises) every fader by the same amount so the mix sums to the "
  "pre-master range, with more headroom for the more dynamic settings: Light -22 LUFS, Natural -21, Balanced -20, "
  "Controlled and Punchy -19. An unlimited mix at that level peaks around -6 to -3 dBTP, so the Main chain and "
  "a mastering engineer have room to work. The balance between the parts doesn't change. With Master for "
  "streaming on, the Main Compressor's makeup brings the level back up into the Limiter.")
P("Pre-master for a mastering engineer", h2)
P("Choose it under Master for streaming. No limiting: the Main fader sets the level and the Limiter is left at "
  "0 dB where it doesn't act - bypass it before you export. Export, then <b>Fine-tune master from an export</b> "
  "sets the Main fader for -18 LUFS or peaks of -6 dBTP, whichever comes first.")
P("Master for streaming", h2)
P("Mix Prep sets the Main chain so the mix comes out near the streaming loudness you choose, with true peaks "
  "under -1 dB: the glue Compressor's makeup gain drives the Limiter (ceiling -1 dB, True Peak on, "
  "threshold 0). Keep the Limiter on when you export.")
bullets([
    "First pass: the level is estimated from the stems, good to about +/-2 dB.",
    "For an exact level: export the mix from the Mix Prep song, click <b>Fine-tune master from an export</b> "
    "and pick that file. Mix Prep measures it, works out the drive the Limiter needs and changes only the Main "
    "Compressor's makeup gain in the Mix Prep song. Close the song first, reopen it, and export again.",
    "This is a quick master for sharing and streaming, not a replacement for a mastering engineer. "
    "Streaming services turn louder masters down to their level anyway.",
], numbered=False)
P("Color buses: Exciter, Bass Grit, Double", h2)
P("Three optional FX channels built from stock plugins. Mix Prep uses each one only if your song has an FX "
  "channel with that exact name; the <b>Color</b> setting (Off / Subtle / Normal / More) sets how much is sent, "
  "and the tonal target or era vibe decides which parts get it.")
bullets([
    "<b>Exciter</b>: Pro EQ (low cut 3.5 kHz, steep) > Red Light Distortion (light) > Pro EQ (high cut 12 kHz). "
    "Air and presence on the lead vocal, backing vocals, acoustics, mandolin and banjo.",
    "<b>Bass Grit</b>: Pro EQ (low cut 700 Hz) > Red Light Distortion (more drive) > Pro EQ (high cut 5 kHz). "
    "The bass stays clean underneath and reads on small speakers.",
    "<b>Double</b>: Chorus in Doubler mode, 18 ms, slow LFO, wide, wet only. The lead vocal in the styles that "
    "double it (60s on the whole song; Pop, 80s, 90s, Indie, Worship in the choruses when Send automation is on) "
    "and the backing vocals.",
    "Pre-processed tracks get less; Folk and the 50s get almost none.",
    "<b>Color</b>: Off / Subtle / Normal / More / Heavy (each step about 3-4 dB more send).",
    "<b>Color column</b> in the track list: <i>Auto</i> follows the style; or pick <i>None</i>, <i>Exciter</i>, "
    "<i>Double</i>, <i>Exciter + Double</i> or <i>Grit</i> for any part - an acoustic double for width, the "
    "exciter on backing vocals. Picks work even with Color set to Off.",
    "<b>Color comes in</b>: <i>All the time</i> (steady sends), <i>Choruses and bridge</i> (full there, 12 dB "
    "back elsewhere - uses the Arranger Track names, or the loudest sections without one), or <i>Follow the "
    "energy</i> (about 1.5 dB less for every dB a section is under the fullest one, at most 12 dB). Written as "
    "send automation, even with Send automation off.",
], numbered=False)
P("Stereo width", h2)
P("Add <b>Binaural Pan</b> to the Main bus (first in the chain, before Pro EQ, Compressor and Limiter) and "
  "leave <b>Stereo width</b> ticked. The first pass sets it to 100% (no change). <b>Fine-tune master from an "
  "export</b> then measures how wide your export is and nudges the width toward what the tonal target "
  "(or era vibe) usually sounds like, or toward your reference track if you loaded one.")
bullets([
    "Width is the side level against the middle: about -20 dB is near mono (50s), -10 dB a natural stereo "
    "mix, -6 dB very wide (60s hard-panned).",
    "Gentle by design: it closes half the gap, stays within 75-125% (down to 50% for the 50s vibe), and "
    "leaves anything within 2 dB alone.",
    "Mono safety first: it won't widen a mix whose sides are already weakly related, and narrows one with "
    "negative correlation (cancels in mono).",
    "A wide low end is flagged, not fixed: Binaural Pan widens or narrows everything, so keep bass, kick and "
    "the lows of pads centered at the track.",
    "Loudness is only changed when Master for streaming is on; the width is set either way.",
], numbered=False)
P("Coarse pans", h2)
P("Snaps the pan sliders to five positions: L100, L50, C, R50, R100. Handy for quick, consistent "
  "placement.")


# ---------------- 5 ----------------
P("5. The track list", h1)
table([
    ["Column", "What it is"],
    ["Use", "Untick to leave a file out of the analysis and the song."],
    ["Play", "Previews the track (Windows)."],
    ["File", "The file name."],
    ["Role", "What the track is (Lead vocal, Backing vocal, Kick, Snare, Hi-hat, Toms, Overheads, Drum "
             "room, Shaker, Tambourine, Percussion, Bass, Acoustic, Electric, Lead guitar, Mandolin, Banjo, "
             "Steel, Dobro, Fiddle, Harmonica, Piano, Organ, Pad/synth, Strings, Choir, Other). Role drives "
             "almost every decision, so check it first."],
    ["Pan", "Slider from L100 through C to R100 (steps of 5, or the five coarse positions)."],
    ["Depth", "Slider: Back, Far, Normal, Near, Front (see section 6)."],
    ["Protect", "Tick for the must-haves of the song, the parts the mix is built around (see below). "
                "The lead vocal is ticked by default."],
    ["Pre-processed", "Tick a part that arrives already compressed and EQ'd - tracked through outboard gear, "
                      "or a VST preset with its own processing. It still gets what it needs to fit the mix "
                      "(clash carving, room for the vocal and the kick, front/back tone, level), but only light "
                      "leveling (about 1 dB at 2:1, slow attack), no second compressor, sound-shaping cuts at "
                      "half strength, no brightening lifts, and half-size tone-balance moves."],
    ["Note", "<i>stereo</i> for stereo files; <i>by sound - check</i> when the role was guessed from the "
             "audio rather than the name."],
], [1.1, 5.5])
P("Changing the role or depth of one row of a numbered set (BGV 1, BGV 2...) carries down to the rows "
  "below it that still had the old value, so a whole stack can be set at once. Sliders you haven't touched keep following the Panning strategy and "
  "the roles.")
P("Protect", h2)
P("Depth says where a part sits; Protect says the song can't lose it. A protected part is never cut, turned "
  "down or tucked by the automatic rules:")
bullets([
    "No tone-balance cuts or fader trims on it; the other parts and the Main EQ make the adjustment.",
    "In a frequency clash the other part makes room, except against the lead vocal (a protected part gets "
    "only a light dip while the vocal sings) and against kick and bass in their own low end.",
    "Not held down as a late layer, as clicky percussion or under the lead vocal's loudest moments, not "
    "tucked under the vocal by the automation, and never listed as a part to thin out.",
])
P("Protect only a few parts (lead vocal, the signature guitar or piano line). If everything is protected, "
  "nothing gives way.", note)
P("Remembered choices", h2)
P("Your roles, pans, depths and Use ticks are saved with each song (in its Mix Prep folder) and come back "
  "the next time you open that song. The settings from your last run come back when you start the app.")

P("6. Depth and the soundstage", h1)
P("Depth places each part front-to-back, the way listeners hear a real stage: closer things are louder, "
  "brighter and drier; farther things are softer, warmer and wetter.")
table([
    ["", "Level", "Tone", "Reverb", "Conflicts"],
    ["Front", "up to +3 dB", "a little brighter (air shelf up to +1.5 dB)", "about 2 dB less", "wins"],
    ["Near", "about +1.5 dB", "slightly brighter", "slightly less", "leans its way"],
    ["Normal", "as balanced", "as balanced", "as set", "by role"],
    ["Far", "about -1.5 dB", "slightly softer top", "slightly more", "leans away"],
    ["Back", "up to -3 dB", "softer top, warmer (up to -2 dB)", "about 3 dB more", "yields"],
], [0.8, 1.1, 2.3, 1.3, 1.1])
P("Defaults: lead vocal <b>Front</b>; the band (drums, bass, guitars, keys) <b>Normal</b>; backing vocals, "
  "strings, pads, organ, room mics, percussion and effects <b>Back</b>. Kick and bass keep their tone "
  "wherever you put them. When the mix needs more top end, parts placed at the back are left warm.")


# ---------------- 7 ----------------
P("7. Volume automation", h1)
P("Mix Prep writes volume-lane automation into the song copy so the mix moves with the song. It works "
  "on top of the fader levels: each lane starts at the fader and moves a few dB around it, changing per "
  "phrase (about every two bars) with short ramps. The channels are set to Read so you hear it straight away.")
table([
    ["Layer", "What it does"],
    ["Rides", "Holds the lead vocal steady against the band phrase by phrase (soft lines up, loud lines down, "
              "up to +/-3 dB). Keeps backing-vocal stacks steady. Pulls back any other part where it jumps out."],
    ["Fills", "Between vocal phrases, fill instruments (lead and electric guitar, piano, steel, fiddle, dobro, "
              "mandolin, banjo, harmonica) come up about 1.5 dB. Pads, strings, organ and choir tuck down about "
              "1 dB while the lead sings."],
    ["Section shape", "The fullest sections (usually the choruses) get about +1 dB. Sections with many parts "
                      "playing get ideas to thin the mix for effect: the parts that add least, listed in the "
                      "report. Nothing is muted for you."],
], [1.35, 5.25])
P("Gentle is about 60% of these amounts, Strong about 140%. The report's Volume automation section lists every "
  "track's range and the time of each change. Edit, redraw or delete any of it in Studio Pro.")

P("Song sections from the Arranger Track", h2)
P("If the song has sections on its Arranger Track (Intro, Verse 1, Chorus, Bridge, Outro...), Mix Prep uses "
  "their names and times instead of guessing sections from the audio. Sections named Chorus (or Refrain, Hook) "
  "are the big ones: they get the section lift, the drier lead reverb and the doubler. Intro, Outro, Solo and "
  "Break sections count as the sparse ones. The report lists them by name. Without an Arranger Track, Mix Prep "
  "guesses as before.")
P("Send automation", h2)
P("Subtle effects that change with the song, on the vocals, written as send-level lanes under each track "
  "('Send Level - ReverbA' and so on, in Read). <b>Send automation</b> sets the strength - Off, Gentle, Normal "
  "(subtle), Strong - and three layers can be switched on and off:")
bullets([
    "<b>Section space (dry/wet)</b>: vocal reverb +1.5 dB in the sparse sections; the lead vocal 1 dB drier in "
    "the fullest ones so it stays clear. The band's reverb is left alone.",
    "<b>Delay throws (trailing echoes)</b>: the lead vocal's delay send rises on the last word before a gap of a "
    "bar or more, so the echoes trail into the space. Choose where (after every phrase, at most every 2 or 4 "
    "bars, or section ends only), the amount (+3 to +12 dB over the baseline, default +6), and whether lead "
    "instruments (lead guitar, steel, fiddle, harmonica, dobro, sax, synth lead) get throws on their own phrase "
    "ends too. The echo type is the track's delay send (set by Delay).",
    "<b>Reverb swells into breaks</b>: the vocal reverb +2 dB on the last line before a long break.",
])
P("<b>A dedicated throw echo (optional).</b> Add an FX channel named <b>Throw</b> with a Beat Delay to your "
  "template (route its output to ReverbB if you like echoes that bloom). Mix Prep then sets it - 1/4 note, "
  "about four repeats, filtered 400 Hz-4.5 kHz - and gives the lead vocal a send to it that stays off except "
  "on the throws, opening to the vocal's delay level plus the throw amount. The normal Delay A send keeps "
  "doing its everyday job. Without a Throw channel, the throws ride Delay A.")
P("Every point is an offset from the send level Mix Prep sets, so moving a lane up or down in Studio Pro keeps "
  "the shape. Edit, thin out or delete any of it by hand.", note)

P("8. How it builds the mix", h1)
P("You don't need to know this to use Mix Prep, but it helps when reading the report.")
table([
    ["Stage", "What happens"],
    ["Process for a reason", "Every move comes from a measurement: a compressor only where the level swings, an "
                             "EQ cut only where there is a resonance, mud or a clash, a lift only where the mix "
                             "is short of the target. Balance (faders and pans) carries the mix; processing helps."],
    ["Chain per track", "HPF, Comp 1, EQ, Comp 2, Transient / Sibilance / Harshness, Mod FX, Delay, Reverb, "
                        "Pan, Level. HPF, gate, Comp 1 and EQ live in the Fat Channel."],
    ["Low end", "Only kick and bass own the lows. Everything else gets as much high-pass as it can take, "
                "and a low shelf where it overlaps them. Bass is matched to the kick and ducked by it "
                "(sidechain on the bass Compressor, its sidechain filter passing only 30-150 Hz - 40-120 Hz when "
                "the key is a full drum mix - so only the kick's low end triggers it). Kick loses some "
                "'cardboard' around 400 Hz, bass some mud around 250 Hz (not on already-processed drums)."],
    ["Mic pairs", "Kick In/Out, Snare Top/Bottom, DI/Amp and similar pairs are treated as one instrument. "
                  "Polarity and timing are checked and written into the song (polarity flip, track delay)."],
    ["Drum balance", "Kick and snare level-matched, toms to the snare, overheads set the cymbals, "
                     "room under the overheads. Harsh cymbals get a dynamic EQ band."],
    ["Vocals", "Lead about 6 dB over the backing vocals; big stacks lowered as a group so they stay under "
               "the lead where they sing together. De-essing by dynamic EQ."],
    ["Fit in time", "Checks every moment of the song, not just averages: the lead's 1-4 kHz is kept clear, "
                    "the core (lead and Front parts, kick, snare, bass) stays on top, and the supporting "
                    "parts fit around it."],
    ["Problems", "Steady ringing peaks get narrow cuts; ringing that comes and goes gets a dynamic band. "
                 "Less is more: only real problems are treated."],
    ["Tonal balance", "Predicts the whole-mix spectrum and nudges tracks gently (at most +3 / -4 dB, and "
                      "no more than six parts per octave). The broad remainder goes to one gentle Pro EQ on "
                      "Main (within +/-3 dB)."],
    ["Main bus", "Glue Compressor (1-2 dB on the loudest parts), the tone Pro EQ, and a Limiter at -1 dB "
                 "ceiling. With Master for streaming on, the Compressor's makeup drives the Limiter to the "
                 "chosen loudness."],
], [1.35, 5.25])

# ---------------- 8 ----------------
P("9. What it writes", h1)
P("Everything goes into a <b>Mix Prep</b> folder next to the song (never inside Media):")
table([
    ["File / folder", "Contents"],
    ["Mix Script.html", "The full report (opens in your browser)."],
    ["Mix Script.txt, mixscript.json", "The same in plain text and machine-readable form."],
    ["Fat Channel Presets", "One preset per track (MP &lt;track&gt;.preset)."],
    ["Pro EQ Presets", "'EQ Fix' presets for tracks that need extra bands, and <b>MP Main Tone</b> "
                       "for the Main bus."],
    ["Compressor Presets", "Comp 2, sidechain duck and Main glue settings."],
    ["&lt;song&gt; (Mix Prep).song", "Next to your original song: the ready-to-open copy."],
    ["mixprep-settings.json", "Your remembered choices for this song (saved when you run it from the window)."],
], [2.1, 4.5])
P("The song copy has every channel's presets, fader, pan, polarity, track delay, sidechains and FX sends "
  "set; the Volume lanes filled with the automation; the four FX channels' Mixverb and Beat Delay set; and the Main Compressor, Pro EQ and Limiter set.")


# ---------------- 9 ----------------
P("10. Reading the report", h1)
table([
    ["Section", "What to look at"],
    ["Settings line", "Confirms the style, the tonal target actually used, and the tempo."],
    ["Song map", "Sections (A, B, C...) and when each track plays. The star marks the fullest section."],
    ["Overview", "Every track's role, bus, loudness, fader, pan and sends on one table."],
    ["Mix balance", "Blue line: the predicted mix. Dashed: the target (the Mix style, or your reference track). Orange dotted: the tracks alone, "
                    "before the Main EQ. Below it, the tone moves and the Main EQ settings. If a band still "
                    "misses, it says so."],
    ["Volume automation", "Each track's automation range and change times, and ideas to thin crowded sections."],
    ["Fit in time", "Stack and lead-clearance moves, and <b>Moments to check</b>: big jumps (entries after "
                    "stops, stacks coming in). Listen to those spots first."],
    ["Mono check", "Parts that lose level folded to mono (phones, store speakers) and what to do."],
    ["Normalized tracks", "The gain each file got, and any file held back by its peaks."],
    ["Master bus", "Glue compressor and limiter settings, and the streaming target when it's on."],
    ["Studio Pro song", "What was written into the song, and anything missing (e.g. a plug-in to add)."],
    ["Conflicts", "Pairs of tracks fighting in the same band at the same time, and the plan for each."],
    ["Track by track", "Every stage of each track's chain with the reason for each setting."],
], [1.4, 5.2])

P("11. Tips", h1)
bullets([
    "Listen first, then read. The report explains the mix; your ears decide it.",
    "Start with roles. A wrong role (a BGV marked as lead, a pad marked as guitar) skews everything else.",
    "Use Depth to stage the song, not faders. Pull a part back with the slider and it gets the level, "
    "tone and reverb of a part that's farther away.",
    "For dense arrangements, lower <b>Match the target</b> to 60-80%.",
    "With Master for streaming off, bypass the Main Limiter when you export for mastering, so the mastering "
    "stage gets the headroom. With it on, keep the Limiter on.",
    "Very quiet or very hot stems: use Normalize tracks once before anything else.",
    "Check the <b>Moments to check</b> times and the mono fold-down before you call it done.",
    "You can swap the Main Pro EQ for any EQ you like (e.g. a mastering EQ) and copy the moves by ear.",
])

P("12. Troubleshooting", h1)
table([
    ["Problem", "What to do"],
    ["Windows blocks the app", "SmartScreen: <i>More info</i>, then <i>Run anyway</i>."],
    ["A track is missing from the results", "Silent or empty files are skipped; the report lists them."],
    ["The report says a plug-in is missing", "Add the named plug-in to that channel (or Main) in the "
                                             "template, save, and run again. The preset files are written "
                                             "either way."],
    ["A role is wrong", "Fix it in the track list (it's remembered) and run again."],
    ["The app closes with an error", "Details are in <b>MixPrep-error.log</b> in your user folder."],
], [2.3, 4.3])

P("13. Command line", h1)
P("Everything can also run without the window:", body)
S.append(Paragraph('<font face="Courier" size="9.5">MixPrep.exe --song "C:\\Songs\\My Song\\My Song.song" '
                   '--style Country --mix_style "Modern Nashville" --match 75 --bpm 131</font>', body))
P("Other options: --folder, --dynamics, --feel, --vocal, --panning, --space, --delay, --automation, --master, "
  "--reference FILE, --normalize, --protect \"Lead Vox,AG\", --restore (put the originals back), --finetune EXPORT (with --song). "
  "Without a track list, the default roles, pans and depths are used.", small)

doc = SimpleDocTemplate(OUT, pagesize=letter, leftMargin=0.9 * inch, rightMargin=0.9 * inch,
                        topMargin=0.85 * inch, bottomMargin=0.85 * inch, title="Mix Prep User Guide",
                        author="Mix Prep")
doc.build(S, onFirstPage=lambda c, d: None, onLaterPages=footer)
print("ok")
