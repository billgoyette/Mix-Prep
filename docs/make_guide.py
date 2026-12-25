from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
                                ListFlowable, ListItem, KeepTogether, CondPageBreak)

import glob
import os
import re as _re
_HERE = os.path.dirname(os.path.abspath(__file__))
# the guide's version is the app's version, and the file is named for it
VERSION = _re.search(r'__version__ = "([^"]+)"',
                     open(os.path.join(_HERE, "..", "mixprep", "__init__.py")).read()).group(1)
OUT = os.path.join(_HERE, f"Mix-Prep-User-Guide-{VERSION}.pdf")
for _old in glob.glob(os.path.join(_HERE, "Mix-Prep-User-Guide*.pdf")):
    if os.path.abspath(_old) != os.path.abspath(OUT):
        os.remove(_old)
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


h3 = ParagraphStyle("h3", parent=body, fontName="Helvetica-Bold", fontSize=11.5, leading=15, spaceBefore=8,
                    spaceAfter=3)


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
P("The Studio Pro starting-point song (template)", h2)
P("Mix Prep doesn't add plug-ins or channels to your song. It fills in the ones that are already there: it "
  "sets every insert's settings, the faders, pans and sends, and writes the automation. So the song needs the "
  "right plug-ins in place before Mix Prep runs. Set this up once, save it as a template, and start every mix "
  "from it. Everything below is stock Studio Pro.")

P("Step 1 - The song itself", h3)
bullets([
    "Create a new song at your project's sample rate and bit depth (the stems' own, usually 48 kHz / 24-bit).",
    "Set the song tempo (and any tempo changes) to match the recording. Mix Prep reads the tempo map to "
    "time the delays, release times and automation.",
    "Show the <b>Arranger Track</b> and leave it in the template. After you import a song, add sections over "
    "it: Intro, Verse 1, Pre-Chorus, Chorus, Bridge, Solo, Outro. Mix Prep reads their names and times: "
    "Choruses get the section lift and the doubler, Intro/Outro/Solo/Break count as the sparse sections. "
    "Without sections Mix Prep guesses them from the audio.",
])

P("Step 2 - One audio track per stem, with three inserts", h3)
P("Make an audio track for each stem you usually have (Kick, Snare, OH, Bass, AG, EG 1, VOX, BGV 1...). "
  "Unused tracks in the template are fine; delete them per song or leave them empty. On <b>every</b> audio "
  "track add these inserts, in this order (drag each from the Browser's Effects tab onto the channel's "
  "Inserts, or click the + on the Inserts panel):")
table([
    ["Slot", "Plug-in", "What Mix Prep puts there"],
    ["1", "<b>Fat Channel</b>", "High-pass filter, gate/expander, the main compressor (Comp 1) and the "
                                "4-band EQ. Required: a track without it gets no processing."],
    ["2", "<b>Pro EQ</b>", "The 'EQ Fix' moves: ringing notes, de-esser and dynamic EQ bands, and the "
                           "extra tone moves that don't fit in the Fat Channel. Set flat if not needed."],
    ["3", "<b>Compressor</b>", "The second compressor (lead vocal glue) or the sidechain duck (bass ducked "
                               "by the kick). Set to 1:1 (does nothing) if not needed."],
], [0.5, 1.2, 4.9])
bullets([
    "Leave the plug-ins at their defaults. Mix Prep overwrites every setting and names the preset "
    "(MP VOX, MP Bass - EQ Fix duck from Kick...). Slots it doesn't need are set neutral, never removed.",
    "If a track needs more than you gave it (a second Compressor, say), the report's 'Studio Pro song' "
    "section says <i>VOX: needs 1 Compressor more</i>. Add it and run again.",
    "Your own plug-ins (Vocal Strip, amp sims, third-party EQs) can stay in other slots; Mix Prep leaves "
    "them alone. Put them after slot 3 so Mix Prep's chain comes first. Note that <i>every</i> Fat Channel, "
    "Pro EQ and Compressor on the track is Mix Prep's: extra ones are set flat / 1:1, so use a different "
    "plug-in for your own moves.",
    "<b>Sends:</b> nothing to do. Mix Prep adds the sends to the FX channels itself and sets their levels.",
    "<b>Volume lane:</b> for volume automation, each track needs a Volume automation lane. Open the track's "
    "automation (press A), choose <i>Volume</i> for the lane and click once to add a point. Mix Prep replaces "
    "the whole lane and sets the track to Read. Send lanes it creates by itself.",
    "<b>Track names:</b> after importing, each track's name should match its stem file name (Mix Prep treats "
    "spaces and underscores alike: <i>Acoustic Guitar 1</i> = <i>Acoustic_Guitar_1</i>). Name the tracks so "
    "the role is clear: Kick In, Snare Top, OH, Bass DI, AG, EG L, VOX, BGV 1, Harmonica.",
])

P("Step 3 - The FX channels", h3)
P("Make an FX channel for each row below: drag the first plug-in from the Browser into the empty space at "
  "the right of the console (this creates an FX channel with it), add any further plug-ins below it in the "
  "order shown, then double-click the channel name and rename it. Leave every FX channel's output on Main "
  "and its fader at 0 dB. All plug-ins can stay at their defaults - Mix Prep sets them.")
table([
    ["Name", "Inserts, in order", "Job"],
    ["<b>Reverb A</b>", "Mixverb", "Vocal plate (lead and backing vocals, snare)"],
    ["<b>Reverb B</b>", "Mixverb", "Room / hall for the band"],
    ["<b>Delay A</b>", "Beat Delay", "Slapback or 1/4-note echo, by style"],
    ["<b>Delay B</b>", "Beat Delay", "1/4-note or dotted-1/8 echo, by style"],
    ["<b>Throw</b>", "Beat Delay", "Optional. Echo used only on the vocal's delay throws. Tip: route its output "
                                   "to Reverb B so the echoes bloom."],
    ["<b>Blend</b>", "Mixverb", "Optional. A very short room you shouldn't hear as reverb: it puts parts "
                                "recorded one at a time in the same space"],
    ["<b>Exciter</b>", "Pro EQ, Red Light Distortion, Pro EQ", "Optional. Air and presence on vocals and "
                                                               "acoustics"],
    ["<b>Bass Grit</b>", "Pro EQ, Red Light Distortion, Pro EQ", "Optional. Bass harmonics that read on small "
                                                                 "speakers"],
    ["<b>Double</b>", "Chorus", "Optional. Vocal doubler (Mix Prep switches it to Doubler mode)"],
], [1.1, 2.3, 3.2])
bullets([
    "Names are matched without regard to capitals, spaces or punctuation (ReverbA = Reverb A), and common "
    "alternatives work: Doubler, Dbl or ADT for Double; Grit or Bass Dist for Bass Grit; Throws for Throw; Ambience or Glue for Blend; "
    "Plate / Hall for Reverb A / B; Verb A, Dly A and so on.",
    "The four main FX channels are always used. The optional ones are used only when they exist; without "
    "them Mix Prep simply skips those sends. If one of the four main ones is missing, the report says so.",
    "Don't put a reverb on the Main bus: with Reverb A and B as sends it would put reverb on the kick and "
    "bass too. The report warns if it finds one.",
    "Mix Prep sets the reverb and delay settings from the Space, Delay, tempo and era vibe. Use the plug-ins "
    "named here: they are the ones whose settings it writes.",
])

P("Step 4 - The Main bus", h3)
P("On the Main channel's Inserts, in this order:")
table([
    ["Slot", "Plug-in", "What Mix Prep does with it"],
    ["1", "<b>Binaural Pan</b>", "Stereo width. Set to 100% on the first pass; 'Fine-tune master from an "
                                 "export' then sets the width for the style or the reference track."],
    ["2", "<b>Pro EQ</b>", "Gentle whole-mix tone toward the Mix style target (within +/-3 dB), plus a 40 Hz "
                           "low cut (12 dB/oct) that trims inaudible sub-bass rumble."],
    ["3", "<b>Compressor</b>", "Glue (1.25:1 to 2:1 by Dynamics) and the makeup gain that drives the "
                               "Limiter when Master for streaming is on."],
    ["4", "<b>Limiter</b>", "Peak catcher at -1 dB, or the streaming limiter (ceiling -1 dB, True Peak on). "
                            "Left at 0 dB for Pre-master - bypass it before you export."],
], [0.5, 1.2, 4.9])
bullets([
    "Leave the Main fader at 0 dB. Mix Prep only moves it for Pre-master.",
    "Mix FX such as Console Shaper can stay; Mix Prep doesn't change them.",
    "Main bus Compressor, Tone EQ and Stereo width can each be switched off in Mix Prep's settings if you "
    "prefer to set them yourself.",
])

P("Step 5 - Save it as a template", h3)
bullets([
    "Save the song, then save it as a template (File menu) or keep it as a clean starting copy you duplicate "
    "for each new song.",
    "Optionally group your usual tracks into buses (Drums, Guitars, BGV). Mix Prep sets the tracks; the buses "
    "stay at your settings.",
])

P("Each new song", h3)
bullets([
    "Start from the template and import the stems onto their tracks, all starting at the top of the song.",
    "Check the tempo, add the Arranger sections, and rename tracks to match the stems where needed.",
    "Save, close the song in Studio Pro, and point Mix Prep at the .song file. Mix Prep finds the stems in "
    "the song's Media folder.",
    "Mix Prep writes a copy, <i>Song (Mix Prep).song</i>, next to yours; your original is never changed. "
    "Open the copy, listen, adjust the settings in Mix Prep and run again as often as you like.",
    "Read the 'Studio Pro song' section of the report for anything it couldn't do (a missing plug-in, FX "
    "channel or Volume lane).",
], numbered=True)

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
  "for most songs. The settings sit on five tabs:")
bullets([
    "<b>Style &amp; tone:</b> Musical style, Mix style (tonal target), era vibes, Reference track, Match the "
    "target, Feel, Tempo.",
    "<b>Balance:</b> Vocal position, Dynamics, Panning strategy and coarse pans, Drum tracks, Pre-processed "
    "tracks, EQ amount, Compression amount, Balance approach (Standard or Mono first), Kick duck, Masking "
    "dips, Supporting parts.",
    "<b>Space &amp; color:</b> Depth / ambience, Delay use, Color and when it comes in.",
    "<b>Automation:</b> Volume automation and its layers, Send automation and its layers, Delay throws.",
    "<b>Main &amp; checks:</b> Master for streaming, the Main bus inserts, the Vocal space, Balance and Car &amp; "
    "room checks, VCA groups, and Normalize tracks.",
], numbered=False)
P("Mix Prep opens on the tab you used last.")
table([
    ["Setting", "Choices", "What it changes"],
    ["Musical style", "Country, Folk, Alt Folk, Americana, Praise &amp; Worship, Pop, Indie Pop, Rock, Ballad, Hip-Hop / Trap, "
     "plus any style you've learned (shown as \"Name (learned)\")",
     "Overall approach: compression character, which tonal target Auto picks, default pans and places. A learned "
     "style also sets the family levels, the vocal target and the tonal target (see Learned styles)."],
    ["Dynamics", "Light, Natural, Balanced, Controlled, Punchy",
     "How much compression. A part is compressed only when its level actually moves around (lead vocal and "
     "bass always, to hold them steady against the band); a part that is barely uneven gets only a light "
     "touch. Light is the gentlest (about 1.5 dB on the parts that need it, no second compressor, lighter Main glue - compression adds up across tracks and the bus); Natural is next, Controlled holds levels tighter, Punchy uses slower attacks so hits "
     "come through."],
    ["Feel", "Laid-back, Steady, Driving", "Compressor and delay timing (releases follow the tempo)."],
    ["Vocal position", "Upfront, Balanced, Blended",
     "Where the lead vocal sits over the band, aimed at the Style's industry target (or your learned style's): "
     "Upfront aims at the top of the range, Balanced the middle, Blended the bottom. After the balance is built, "
     "Mix Prep measures the vocal on its model of the mix (counting the lead's own exciter, doubler, plate and "
     "delay as vocal - checked against separated stems of real mixes) and, if it's outside that range, moves it to "
     "the middle "
     "of it (at most +6 / -3 dB; backing vocals follow the same move, so the harmonies keep their place under the lead). "
     "This runs last, after the balance and car-test fixes, so they can't undo it. Inside the range nothing moves. The Vocal space "
     "report shows what moved. Blended also skips the complementary EQ that clears space for the vocal."],
    ["Panning strategy", "Natural stage, Wide, LCR, Narrow",
     "Default pans for every slider you haven't touched. Pairs spread evenly (vocal stacks about "
     "L50/R50, guitars L100/R100 on Natural). Wide and LCR also take a lone mandolin, banjo, resonator, steel, "
     "fiddle or harmonica out of the center (hard to the lighter side), leaving it to the lead, bass and kick."],
    ["Depth / ambience", "Dry, Intimate, Room, Spacious, Big", "Reverb amount, size and pre-delay."],
    ["Delay use", "Minimal, Slapback, Rhythmic, Ambient", "Delay times and send levels."],
    ["Reverb A plays", "As in the song, Mixverb, Studio Verb",
     "Which plug-in plays on Reverb A (the vocal plate). Put both on the channel in your template; Mix Prep switches "
     "the chosen one on, bypasses the channel's other reverbs, and sets the decay of every Mixverb and Studio Verb "
     "on the channel for the song - so you can also switch between them in Studio Pro and compare like with like. As in the song keeps "
     "whatever you have switched on (and sets it if it's a Mixverb or Studio Verb)."],
    ["Reverb B plays", "As in the song, Mixverb, Room Reverb, Room Reverb (picked by vibe)",
     "The same for Reverb B (the band's room or hall). Room Reverb plays as you dialed it. Picked by vibe sets its "
     "room from the era vibe in Mix style (small studio room, live room, wood room, echo chamber, smooth hall, big "
     "hall) or, without a vibe, from Space (Dry/Intimate: S. Room; Room: Room 12 m; Spacious: M. Hall; Big: L. "
     "Hall) - type, size and dampness. Your Length and Pre trims stay: they're offsets from the room's own sound, "
     "and a bigger room still means a longer tail."],
    ["Blend plays", "As in the song, Mixverb, Room Reverb, Room Reverb (picked by vibe)",
     "The same for the Blend channel. Picked by vibe always gives a small damped room (S. Room, 5 m) - glue, not a "
     "room you hear."],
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
    ["Phrase leveling", "Off, Gentle, Medium; on Vocals, Vocals and bass, or All but drums and percussion",
     "Evens out phrase-to-phrase level the way riding the fader would, but only where the intent is clear. Each "
     "phrase (a vocal line between breaths; for instruments a stretch of at least 1.5 s between rests, so the "
     "groove's accents stay) is compared with the phrases in the 7 s before and after it. Only where those two "
     "sides agree - a steady passage - does a phrase that sticks out move part of the way back (Gentle half, up to "
     "3 dB; Medium three quarters, up to 4.5 dB). Where the level is moving (a build, a drop, a quiet verse into a "
     "loud chorus) nothing is touched, and a line more than 7 dB off its neighbours (a shout, a whisper) is taken "
     "as meant. Gain changes ramp in the gaps, never mid-note. Like Normalize it rewrites the WAVs in place "
     "(after normalizing), keeps the originals in Mix Prep/Originals, and running it again changes very little. "
     "When Normalize or Phrase leveling rewrites any file, Mix Prep clears the song's Cache folder so Studio Pro "
     "redraws the waveforms the next time the song opens. Mix Prep remembers what it has done to each file (in "
     "Mix Prep/Originals/processed.json, with a fingerprint of the file as it left it): if some files were already "
     "normalized or phrase-leveled and haven't changed since, it lists them with the setting and date and asks - "
     "Yes skips those files, No does them again, Cancel stops. The \"go ahead\" question that follows counts only "
     "the files that will really be rewritten, and doesn't appear at all when every file is skipped. The track "
     "list's notes show what was already done to each file (\"normalized 2026-12-25 (-18 dBFS RMS)\"). A "
     "re-recorded or re-exported file counts as new; Restore originals clears the record."],
    ["Main multiband", "Off, Smooth (default), Medium, Firm",
     "Sets the Multiband Dynamics on Main, if your template has one (after the Pro EQ, before the Limiter). Five "
     "bands, split by four crossovers into the five zones that matter in a mainstream country mix: <b>Low</b> "
     "(kick, bass, a programmed 808) below about 100 Hz - moved to just above the song's measured bass and kick "
     "fundamentals, 80-120 Hz; <b>Body</b> (warmth, boom, mud) to 400 Hz; <b>Core</b> (lead vocal, acoustic and "
     "piano body, snare) to 2 kHz; <b>Presence &amp; twang</b> (vocal intelligibility, pick attack, Telecaster, "
     "banjo, steel - and harshness) to 6 kHz; <b>Air &amp; sparkle</b> (acoustic shimmer, cymbals, fiddle and "
     "steel sheen, sibilance) above. Hip-Hop / Trap splits at 70 / 300 / 2k / 6k so the 808 has its own band. "
     "<b>Crossover learn</b> (like Ozone's): each crossover then moves within its zone's window (Low 70-130 Hz and "
     "above the bass/kick fundamentals, Body/Core 300-600 Hz, Core/Presence 1.6-2.8 kHz, Presence/Air 4.5-8 kHz) "
     "to the most natural split in this song's loudest section - where the spectrum dips and the bands either "
     "side move most independently - with a gentle pull toward the usual point. The report lists where each one "
     "landed. Each band's threshold comes from that band's own level in "
     "the loudest section of the song (the choruses, from the song map) in Mix Prep's model of the mix, so it "
     "compresses by the chosen amount on that band's peaks there (the 98th percentile of its level in the loudest "
     "section): 2 dB on Smooth, 4 dB on Medium, 6 dB on Firm; the rest of the chorus gets less and the quieter "
     "sections little or none. The band settings follow iZotope's mastering starting points: 2:1, 100 ms attack, "
     "100 ms release, soft knee (3 dB on Medium, 4 on Smooth, 2 on Firm) - with the Core band a little gentler "
     "(1.8:1) and the Air band a lower threshold (a quarter more on its peaks) with a faster 30 ms attack and 50 ms "
     "release for cymbal and \"s\" spikes. On Medium and Firm the glue Compressor's threshold rises 2-3 dB so "
     "the two don't stack. Off leaves the plug-in as you have it. The thresholds are estimates from the stems - "
     "watch each band's meter and nudge by ear."],
    ["Drum mix repair", "Off, Match the Style, Trap / Hip-Hop, Pop, Rock, Country, Folk, Brushes, Jazz",
     "For a stereo drum mix that needs fixing - a loop, a generated kit (Moises and the like), a harsh printed mix. "
     "Mix Prep measures the kit's octave balance against a finished drum bus in that drum style and writes small "
     "moves: static EQ (at most 3 dB a band, only where it's more than 1.5 dB off), a cut on a harsh bump in "
     "2.5-10 kHz, a dynamic Pro EQ band that dips only when hats and claps spike, glue in the Fat Channel (2:1, "
     "slow attack), and parallel compression on the Compressor's Mix knob (Trap and Pop 30%, Rock 35%, Country "
     "20%, Folk 10%; none for Brushes and Jazz, where the dynamics are the sound). It won't brighten a kit with "
     "nothing above 10 kHz - that only raises hiss. Match the Style picks the drum style from the Style setting. "
     "Off leaves a stereo drum mix as printed. The targets are starting points - adjust by ear."],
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
     "it is set to 1:1 - no compression, only the gain into the limiter. The Tone EQ's low band is a shelf at "
     "80 Hz, or a wide bell at 125 Hz when the build-up sits there over an already light sub, so it doesn't "
     "thin the bottom. With Tone EQ off, the tracks alone "
     "carry the tonal match."],
    ["Reference track", "Any finished song (WAV, MP3, FLAC)", "Optional. Its measured tone replaces the Mix style "
     "target (see Reference track below)."],
    ["Master for streaming", "Off, -14 LUFS (Spotify, YouTube, Amazon), -16 LUFS (Apple Music), -11 LUFS (loud), "
     "Match the reference track",
     "Off leaves the Main chain for a mastering stage. A target sets the Main chain for that loudness "
     "(see Master for streaming below)."],
    ["Tempo (BPM)", "Number, or blank", "Leave blank to detect it. Entering it makes delay and release "
     "times exact."],
    ["Balance approach", "Standard, Mono first",
     "Standard as before. Mono first balances everything as if centred (the worst case for masking - one "
     "speaker), then pans out and trims each panned part by just enough to stay as audible as in that mono "
     "balance, at most 1.5 dB (see Mono first below)."],
    ["Kick duck (bass)", "Pro EQ (low end only), Compressor (whole bass), Off",
     "How the bass makes room for each kick: a Pro EQ band dips only its low end (a rhythmic pulse), or a gentle "
     "2:1 Compressor ducks the whole bass (smoother), or no duck."],
    ["Masking dips", "None, Mild, Medium, Aggressive",
     "How deep other parts dip while the lead vocal or a primary part plays - every dynamic EQ dip keyed from "
     "them, including the leftover-masking dips (see Leftover masking below). Medium, the default, caps each dip "
     "at 3 dB; Mild at 2 dB; Aggressive is the deeper dips Mix Prep used before 0.38 (up to 5 dB). None leaves "
     "them out, and the pads' duck under the vocal with them. The kick duck has its own setting."],
    ["Supporting parts", "Tucked, Normal, Present, Forward",
     "Everything but the core (lead vocal, kick, snare, bass, kit) moves together against it: -1.5, 0, +1.5 or "
     "+3 dB. Normal is the textbook placement (pads about 13 dB under the vocal); Present and Forward keep "
     "supporting parts audible on speakers and in a car, where headphones forgive everything."],
    ["Car & room test", "Report, Report + gentle fixes, Off",
     "What fades with background noise (see Car & room test below). Gentle fixes raise a fading part at most "
     "1.5 dB (beds 2 dB), never into masking a more important part."],
    ["VCA groups", "By family, Keep mine, Off",
     "By family gives the (Mix Prep) song a VCA per family - Drums, Percussion, Bass, Acoustics, Electrics, "
     "Banjo &amp; Reso, Harmonica, Strings, Keys &amp; Pads, Vocals - all at 0 dB. The track list's VCA column "
     "picks each track's group. A VCA already in your template with a matching name (Vocal, Guitars, Keys...) is reused. Keep mine "
     "leaves your VCAs and assignments as they are. See VCA groups below."],
    ["Vocal space check", "Report, Report + gentle fixes, Off",
     "Measures whether the lead vocal floats (see Vocal space below). Gentle fixes move the vocal fader at most "
     "1.5 dB toward the style's target."],
    ["Balance check", "Report, Report + gentle fixes, Off",
     "Measures each part's place in the mix (see Balance check below). Gentle fixes move a buried part up or a "
     "part in the way down, at most 1.5 dB each; primary parts and the lead vocal aren't moved."],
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
  "Primary and Pre-processed boxes first; then run and listen. Too squeezed - lower Compression amount (or tick "
  "Pre-processed on the parts that came in compressed). Too processed or thin - lower EQ amount. Tone too far "
  "from where you want it - change Match the target or the Mix style / reference. Repeat until it is close, "
  "then finish by hand.")
P("Hide settings and Hide tracks", h2)
P("On a smaller screen, click <b>Hide settings</b> above the settings tabs to fold them away and give the track "
  "list the room; a one-line summary of the main settings stays in view. <b>Hide tracks</b> folds the track list "
  "away the same way. Click again to bring either back. Mix Prep remembers which way you left them.")
P("More specific roles", h2)
P("Besides the basic roles, the Role menu has more specific kinds of parts. Each follows its basic role's "
  "rules and changes only what differs:")
bullets([
    "Drums: <b>Drum kit (stereo)</b> (a stereo kit mix), or the pieces - Kick, Snare, Toms, Hi-hat, <b>Cymbals (close)</b> (close mics), "
    "Overheads, Drum room; Percussion, <b>Percussion loop</b>, Shaker, Tambourine, <b>Claps / snaps</b>.",
    "Bass: Bass, <b>Upright bass</b>, <b>Synth bass / 808</b>.",
    "Guitars: Acoustic, <b>strummed</b> or <b>fingerpicked</b>; Electric, <b>clean</b> or <b>distorted</b>; Lead guitar; "
    "<b>Rubber bridge</b>: <b>Rubber - plucked</b> (the default), <b>Rubber - strummed</b> (a muted, percussive "
    "strum: a little lower, more of a bed) or <b>Rubber - fuzz</b> (through a fuzz or drive). Named Rubber, Rub, RB "
    "or RBG; add Strum/Rhythm for the strummed one and Fuzz/Dist/Drive for the fuzz one. Set about 2 dB under a "
    "normal electric - it's a texture. "
    "A rubber bridge mutes the strings: dark, thumpy, short notes with a soft attack. Mix Prep keeps that: no air, "
    "exciter or treble lifts, a gentle low cut, only a light clean-up of the low-mid thump, no transient taming, and "
    "slow, light compression (2.5:1, 25 ms attack).",
    "Keys and more: Piano, <b>E. piano (Rhodes)</b> (Rhodes or Wurli), Organ, <b>Accordion</b>, Pad/synth, "
    "<b>Synth lead</b>, Strings, <b>Solo strings</b>, <b>Brass / horns</b>, <b>Woodwinds</b>, <b>Sax</b>, "
    "<b>FX / risers</b> (risers, swells, impacts).",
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
P("Export check", h2)
P("Every time you use <b>Fine-tune master from an export</b>, Mix Prep also checks the export the way a mix "
  "reviewer would and opens <b>Export Check.html</b> (in the Mix Prep folder). Nothing is changed - it only "
  "reports, each finding marked ok, note or check:")
bullets([
    "Loudness against your target, and true peak (above -1 dBTP can clip after MP3/AAC encoding).",
    "Loudness range (LRA): how much the song breathes, against what suits your Dynamics setting (Light 7-14 LU, "
    "Natural 6-12, Balanced 5-9, Controlled 4-7, Punchy 4-8).",
    "Tone octave by octave against the mix style target - or your reference track, loudness-matched, so the "
    "louder one doesn't win by being louder. 3 dB or more is flagged.",
    "Harshness in 2-4 kHz and fizz in the top octaves, the usual causes of listening fatigue.",
    "Mono: how much is lost folded to mono, and whether the low end is centered.",
    "With a reference loaded, its loudness, LRA and width side by side with yours.",
], numbered=False)
P("Vocal space: does the vocal float?", h2)
P("In a well-balanced mix the lead vocal seems to float in the middle - not sitting on top of the band, not "
  "buried in it. The mix script's <b>Vocal space</b> section measures that on Mix Prep's model of your mix (your "
  "stems with the faders, EQ, rides and pans it set), only where the lead sings. Report only - nothing is changed:")
bullets([
    "<b>Vocal over the band:</b> how much louder the lead is than everything else, measured the way a 2023 study "
    "measured hit records (A-weighted, in one-second steps). Targets by style: Country 3-6 dB, Folk and "
    "singer-songwriter 4-8, Americana 3-7, Praise &amp; Worship 3-6, Pop 2-5, Rock 0-3 (Upfront adds 1 dB, "
    "Blended takes 1.5 off). Country, Pop and Rock come from the study; Folk and Worship are estimates from it.",
    "<b>Its own range (0.5-4 kHz):</b> the lead's lead over the band where the words live, and the weakest "
    "third-octave there. A band under the vocal in that range is the usual reason lyrics get lost.",
    "<b>Glimpses:</b> the share of moments in 0.5-4 kHz where the voice is at least 3 dB clear of everything "
    "else - the measure hearing research uses for following a voice in a crowd. Provisional target 40%+.",
    "<b>Centre clearance (1-4 kHz):</b> the lead against the part of the band that sits in the centre with it. "
    "Hard-panned guitars don't compete; centred keys and guitars do.",
    "<b>Steadiness:</b> how much the vocal's level against the band changes phrase to phrase, after the rides.",
    "<b>Dryness:</b> the lead's reverb send against the band's - a dry voice in a wetter bed reads as in front.",
], numbered=False)
P("<b>Calibrate it from records you like.</b> Split a favourite song into its vocal and everything else with "
  "Studio Pro's stem separation (or Moises), export the two files, and click <b>Measure a reference vocal…</b>: "
  "pick the vocal file, then the other one. Mix Prep shows the same numbers for that record and keeps them in "
  "MixPrep-vocal-references.json in your user folder, so the targets can be tuned to the records you hear as "
  "floating.")
P("Balance check: does every part have its place?", h2)
P("Mike Senior's fader trick - pull a part down until it disappears, push it up until it's too loud, and "
  "set it between - measured on Mix Prep's model of your mix. The mix script's <b>Balance check</b> table "
  "shows, for each part (a kick or snare recorded with several mics counts as one):")
bullets([
    "<b>Heard:</b> the share of its own moments where it can be heard through everything else.",
    "<b>Disappears with a pull of:</b> how many dB down before the rest of the mix hides it. A small number "
    "means it's close to buried; 24+ means it's well clear.",
    "<b>Masks a more important part with a lift of:</b> how many dB up before it starts hiding a more important "
    "part (the vocal, a featured instrument). 0 means it's already in the way.",
    "<b>Share of the mix:</b> how much the mix's loudness drops when the part is muted. A part that barely "
    "changes it is buried, or doubling something else.",
], numbered=False)
P("It also flags inversions - a clearly less important part that sounds louder inside the mix than a more "
  "important one in the same range - and checks that featured instruments (fiddle, steel, lead guitar...) are "
  "steady in their own spots. Pads, strings beds and room mics are listed but not flagged as buried: they're "
  "meant to be felt more than heard. With <b>Report + gentle fixes</b>, buried parts come up and parts in the way "
  "come down by at most 1.5 dB, and the report shows the result after the fix.")
P("Leftover masking", h2)
P("Static EQ makes room gently, so sometimes a part still covers the lead vocal or a primary part where it "
  "matters - the vocal's words (1-4 kHz), an instrument's definition (0.5-5 kHz). Mix Prep measures that on its "
  "model of the mix after the EQ and levels, and for the worst one or two offenders per important part adds a "
  "dynamic band to the offender's Pro EQ, keyed from the important part: it dips 1-2 dB only while that part "
  "plays, only at the covered spot. How deep follows <b>Masking dips</b>: Mild 1-1.5 dB (3 dB with the static "
  "cut at most), Medium 1-2 dB (4 dB), Aggressive 1.5-3 dB (5 dB); None adds none. Less is more: if a dip "
  "wouldn't uncover much, it isn't added, and a clean mix gets none.")
bullets([
    "Pro EQ's static bands ignore the sidechain and its dynamic bands follow it, so one Pro EQ on the offender "
    "carries both its static fixes and the keyed dip.",
    "A Pro EQ has one sidechain, so each part listens to one key: the lead vocal first, then the most important "
    "primary part. A part already keyed from something else (the kick, say) is left alone.",
    "Kick and bass aren't dipped for this - their low end is handled by the kick duck.",
    "The mix script's <b>Leftover masking</b> table lists each dip, the static cut it sits on, and how often the "
    "important part was covered there before and with the dip.",
], numbered=False)
P("Mono first", h2)
P("A classic way to mix: get the balance right in mono - on one small speaker, everything in the middle, so "
  "every part has to earn its place by level and EQ rather than by position - then pan the parts out and change "
  "as little as possible. Mix Prep's EQ conflict moves and levels already ignore panning, so they are mono "
  "decisions. <b>Balance approach: Mono first</b> adds the second half:")
bullets([
    "<b>Panning out unmasks.</b> A part panned away from the others is easier to hear than it was in the middle. "
    "Mix Prep measures how much, and trims the part by just enough to be no more audible than in the mono "
    "balance - at most 1.5 dB. Centred parts, the lead vocal and primary parts aren't touched.",
    "<b>Still alive in mono.</b> Studio Pro's channels use a -3 dB pan law: a hard-panned part sits 3 dB lower "
    "than a centred one when the mix is folded to mono. A trim never takes a part below 60% of its mono "
    "audibility, and the report flags any part that would disappear in the fold-down.",
    "The mix script's <b>Mono first</b> table shows each panned part: heard with everything centred, heard in "
    "stereo before and after the trim, and heard in the mono fold-down.",
], numbered=False)
P("Mix Prep pans with the channel panner: mono channels use the -3 dB constant-power law, and a stereo "
  "channel's panner is a balance control (0 dB at centre; panning turns the other side down, so a stereo track "
  "panned hard loses about 3 dB). The checks and trims account for both.")
P("Car & room test", h2)
P("A mix that sounds great on headphones can lose its supporting parts in the car. Headphones hide nothing; a "
  "car's road noise is loud and strongest in the lows and low-mids, exactly where rhythm guitars, keys, pads and "
  "the kick's body live, so the quieter supporting parts go first while the vocal holds. The mix script's "
  "<b>Car &amp; room test</b> plays Mix Prep's model of your mix against two noises and shows, for every part "
  "but the lead vocal, the share of its moments you can still hear:")
bullets([
    "<b>Quiet:</b> no noise - the headphone case.",
    "<b>Room:</b> a pink background about 20 dB under the music.",
    "<b>Car:</b> road noise about 12 dB under the music (A-weighted), falling 5 dB per octave above 100 Hz.",
], numbered=False)
P("A part is flagged when the car takes away more than a third of what you hear of it, or when it's too low to "
  "hear even in quiet (pads, organs and keys placed the textbook 10-15 dB under the vocal often are, in a full "
  "arrangement). <b>Report + gentle fixes</b> raises a fading part by at most 1.5 dB (beds 2 dB), never so far "
  "that it starts masking a more important part. For a bigger change, set <b>Supporting parts</b> on the Balance "
  "tab to Present (+1.5 dB) or Forward (+3 dB): the whole band comes up against the core, and the vocal space and "
  "balance checks show what that does to the vocal.")
P("VCA groups", h2)
P("A VCA fader moves other faders instead of carrying audio: pull the Acoustics VCA down 2 dB and every "
  "acoustic comes down 2 dB, their sends to the reverbs and delays with them (so the wet/dry balance holds), and "
  "Mix Prep's rides keep working underneath. It's the quickest way to rebalance whole families - for the car, "
  "say - without touching the relationships inside each one.")
bullets([
    "<b>By family</b> (the default) puts every track on a family VCA, even a family of one, so the whole mix can "
    "be moved with VCAs: Drums (the kit), Percussion (shakers, tambourines, claps, loops), Bass, Acoustics "
    "(acoustic guitars and mandolin), Electrics, Banjo &amp; Reso (banjo, resonator, steel), Harmonica, Strings "
    "(strings, fiddle, brass, woodwinds), Keys &amp; Pads, Vocals (lead and backing together). They "
    "start at 0 dB, so the mix sounds exactly as Mix Prep made it until you move one. A VCA already in your "
    "template with a matching name is reused - a <b>Guitars</b> VCA takes the acoustics and electrics, a "
    "<b>Vocal</b> VCA the vocals - and set to 0 dB. A track you've put on a VCA of your own stays on it. "
    "A muted track still joins its family's VCA, so if you unmute it later it moves with its group.",
    "<b>Keep mine</b> leaves your VCAs where they are; Mix Prep sets each track's own fader so the overall level is "
    "still what it planned (Studio Pro stores a track's level as its own fader plus its VCA).",
    "<b>VCA column</b> in the track list: each track's group, pre-set to Mix Prep's best guess from its role "
    "(and following the role until you pick one). Pick another group to move it - the mandolin onto Banjo &amp; "
    "Reso, say - or <i>None</i> to keep it off the VCAs. A song from an earlier version with a Strings &amp; "
    "Steel VCA gets it renamed Banjo &amp; Reso.",
    "<b>Off</b> adds no VCAs.",
    "Write VCA moves in Touch with the FaderPort to ride a whole family through the song.",
], numbered=False)
P("<b>Tracks you didn't use are muted</b> in the (Mix Prep) song: the ones you unticked in the track list, and "
  "any already muted in your song. A track whose name didn't match an audio file is left alone, so a naming slip "
  "can't silently drop a part - the report lists it instead.")
P("Learned styles", h2)
P("Teach Mix Prep a style from records you like. In Studio Pro, load a commercial song, use Separate Stems "
  "(vocals, drums, bass, guitar, piano and other; with Moises you can split lead and backing vocals too) and export "
  "the stems with every fader at 0 dB and nothing on Main - one folder per song. The full song can sit in the same "
  "folder: Mix Prep recognises it as the one the stems add up to and uses it for the overall tone. Stem files need "
  "the family in their names (vocals, drums, bass, guitar, piano, other), which Studio Pro's export gives them.")
bullets([
    "<b>Learn a style from stems…</b> (Style &amp; tone tab): pick one song's folder, or a folder of song folders - "
    "Mix Prep works through every song in it. Give the style a name; picking an existing name adds the songs to it "
    "(a song already in it is measured again).",
    "<b>What it learns</b> per family (vocals, backing vocals, drums, bass, guitars, piano/keys, other): its level "
    "against the vocals, its tone (octave balance), its dynamics (how much its level moves, how far its hits stand "
    "out) and its stereo width; and per song, how far the vocal sits over the band and the overall tone.",
    "<b>The composite</b>: the style is the average of all its songs, and Mix Prep keeps how much they vary. Three "
    "to five songs make a steady style; ten is better.",
    "<b>Using it</b>: pick \"Name (learned)\" in Musical style. It runs on the built-in style that was selected when "
    "you first learned it, and on top of that: each family moves toward where the style puts it against the vocals "
    "(at most 3 dB, only past how much the style's own songs vary; the lead vocal never moves and Primary parts are never turned down), the Vocal space "
    "target becomes the style's (+/-1.5 dB), and Mix style on Auto aims at the style's overall tone. The report's "
    "Learned style section shows what moved and compares each family's tone and dynamics with the style.",
    "<b>The file</b>: each style is one .mixstyle file in the \"MixPrep Styles\" folder in your home folder, with "
    "every song's measurements and the composite. Copy it to share the style or keep a backup; delete it to remove "
    "the style.",
    "<b>Limits</b>: separation isn't perfect (some bleed between stems blurs a level by a dB or so - another reason "
    "to learn several songs); it learns families, not single parts (all the guitars arrive as one stem); and "
    "commercial songs are mastered, so it learns balance and tone, not how hard to compress.",
], numbered=False)
P('Command line: <font face="Courier">--learn-style FOLDER --style-name NAME --style Folk</font>.')
P("Checking the mix by ear", h2)
P("The numbers only go so far. Habits from mixers like Bob Clearmountain that catch what a meter can't:")
bullets([
    "Mix at a low level most of the time, and switch between low and louder levels often. A balance that holds "
    "up quiet holds up everywhere.",
    "Check the bass, kick and vocal levels on small, plain speakers (laptop or computer speakers) - ones that "
    "don't flatter the mix.",
    "Don't listen to one part soloed for long; judge it in the mix.",
    "Take breaks, and come back to the mix the next day with fresh ears.",
    "Listen from the next room and in the car before you call it done.",
], numbered=False)
P("Lead vocal brightness without the harshness", h2)
P("A vocal can be fine when sung softly and piercing when pushed. Mix Prep looks for a 2.5-5 kHz band that grows "
  "faster than the mids on the loud notes, and for steady resonances there, and handles both with a dynamic "
  "band that dips only when it gets loud. A fixed cut would dull the vocal under guitars and cymbals. And when the "
  "mix needs more air, it is taken first from the parts that are bright on the hit (snare, hats, picked and "
  "strummed parts, the vocal) rather than from pads and held chords, whose sustained highs tire the ear.", note)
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
    ["Primary", "Tick for the must-hear parts, the must-haves of the song, the parts the mix is built around (see below). "
                "The lead vocal is ticked by default."],
    ["Pre-processed", "Tick a part that arrives already compressed and EQ'd - tracked through outboard gear, "
                      "or a VST preset with its own processing. It still gets what it needs to fit the mix "
                      "(clash carving, room for the vocal and the kick, front/back tone, level), but only light "
                      "leveling (about 1 dB at 2:1, slow attack - up to 1.5 dB if it still moves around a lot), "
                      "no second compressor, and EQ that tidies rather than reshapes: cuts for mud, boom or "
                      "harshness at half strength, a touch of lift (at most +1.5 dB) if it is still thin or dull, "
                      "and half-size tone-balance moves."],
    ["Note", "<i>stereo</i> for stereo files; <i>by sound - check</i> when the role was guessed from the "
             "audio rather than the name."],
], [1.1, 5.5])
P("Changing the role or depth of one row of a numbered set (BGV 1, BGV 2...) carries down to the rows "
  "below it that still had the old value, so a whole stack can be set at once. Sliders you haven't touched keep following the Panning strategy and "
  "the roles.")
P("Bright acoustics", h2)
P("Acoustic guitars, mandolin, banjo and dobro recorded close, or with a bright mic or preamp, often carry more "
  "top than a finished mix wants. Mix Prep compares the part's 5-18 kHz with a studio-ready acoustic; when it is "
  "brighter it gets a gentle shelf cut above 8 kHz (about 1.5-4 dB, half that on Pre-processed parts), keeps its "
  "top out of the mix-balance lifts and the 'up front' brightening, and gets no automatic Exciter send. The "
  "report says how much brighter it measured.", note)
P("Primary", h2)
P("Depth says where a part sits; Primary says the song can't lose it - the must-hear parts. A primary part is never cut, turned "
  "down or tucked by the automatic rules:")
bullets([
    "No tone-balance cuts or fader trims on it; the other parts and the Main EQ make the adjustment.",
    "In a frequency clash the other part makes room, except against the lead vocal (a primary part gets "
    "only a light dip while the vocal sings) and against kick and bass in their own low end.",
    "Not held down as a late layer, as clicky percussion or under the lead vocal's loudest moments, not "
    "tucked under the vocal by the automation, and never listed as a part to thin out.",
    "Never trimmed to keep the lead vocal or the core clear - a primary part counts as core, and the "
    "other parts give way.",
    "Volume automation never rides it down. While it plays, the other parts that crowd its own range "
    "(about an octave either side of where it is strongest) ease back about 1.5 dB, phrase by phrase - the same "
    "room the lead vocal gets. The drums, bass and lead vocal don't move for it.",
    "<b>Backing vocals marked Primary</b> are kept clear but under the lead: each part about 3 dB under it at "
    "the nominal place, 6 dB when placed Back, 1.5 dB at Front (a little more with more than four parts). This "
    "is set last, on the finished balance.",
])
P("Mark only a few parts Primary (lead vocal, the signature guitar or piano line). If everything is primary, "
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

P("Vocal Strip", h2)
P("If a vocal channel has Vocal Strip in its inserts, the Space &amp; color tab's <b>Vocal chain</b> decides "
  "what plays:")
bullets([
    "<b>Both (Vocal Strip bypassed)</b> (default): the stock plug-ins are set and on, and the strip gets the same "
    "starting point, bypassed, named \"MP\" plus the track. Switch between them to compare, then tweak by ear or "
    "press LEARN. The strip's exciter and doubler start off - colour stays on the Exciter and Double sends.",
    "<b>Vocal Strip</b>: the strip is on and does the work, with its own exciter and doubler set from the Color "
    "setting, so the track gets no Exciter or Double sends. The Fat Channel and Compressor are set the same but "
    "bypassed (switch back to compare); the Pro EQ stays on only for what the strip can't do - keyed dips, or an "
    "EQ move that doesn't fit its five bands.",
    "<b>Stock plug-ins only</b>: the strip is bypassed and left as you set it.",
], numbered=False)
P("The strip gets: HPF, Comp 1 (the Fat Channel compressor's numbers), the EQ moves in its five bands (Body and "
  "Air shelves, Low-Mid, Mid and Presence bells), the de-esser frequency, threshold and range, and Comp 2. Its "
  "Delay, Slapback and Reverb start off - the shared Reverb and Delay channels do the space. Mic, mic correction, "
  "gate, voice and style are left as you set them.")
P("<b>Level matching.</b> The strip's compressors work differently from the stock ones: they add their own makeup "
  "(the reduction a -12 dBFS signal would get), Comp 1 listens to peaks and Comp 2 to a 10 ms RMS, where Mix "
  "Prep's numbers are set on a 300 ms level. So the strip's thresholds are raised by how far that track's peaks "
  "(60%) and fast RMS sit over its level in the loud moments, and its Gain knobs take back the automatic makeup "
  "(anything past their 12 dB goes on Output). Both chains then compress about the same and come out within "
  "about a dB of each other.")
P("Making room for every part", h2)
P("Where two parts fight over the same frequencies at the same time, Mix Prep makes room - the primary parts "
  "first, without forgetting the rest:")
bullets([
    "<b>Primaries win.</b> A supporting part that clashes with a primary takes a cut, or a dip only while the "
    "primary plays when they overlap now and then. The lead vocal comes first even over other primaries (a light "
    "dip, never a fixed cut).",
    "<b>Two primaries:</b> a small give-and-take - the lower-priority one -1.5 dB at the clash, the other -1 dB at "
    "the first one's home band.",
    "<b>Every part has a home</b> - the region where it holds the biggest share of the band. A supporting part keeps "
    "its home and gives way elsewhere; when a clash sits in one part's home and not the other's, the other one "
    "gives way there (the kick, snare, bass, lead vocal and Front parts never give way to a supporting part this "
    "way). That spreads the carving across the spectrum instead of hollowing out everyone's low-mids.",
    "<b>Supporting against supporting</b> still gets a small cut (-1.5 to -2 dB) on the lower-priority part, even "
    "when they only clash some of the time.",
    "<b>A limit on cuts:</b> making room takes at most 4 dB from a part in any octave and 6 dB in all. Past that, "
    "a clash with an important part becomes a dip that happens only while that part plays; a clash between "
    "supporting parts is left alone. A primary's own clean-up fixes are capped at -3 dB a band.",
], numbered=False)
P("Arranging on the timeline", h2)
P("Mix Prep reads the song's timeline, so you can arrange before you mix without touching the audio files: trim "
  "a clip's start or end, cut a section out of the middle, move a clip, add fades, or mute a whole track. Each "
  "track is analyzed as it plays in the song - silence where you cut, faded where you faded - so the levels, "
  "sections, clash checks and automation all follow your arrangement.")
bullets([
    "Tracks muted in the song are unticked in the track list and left out (\"muted in the song - left out\"). "
    "Unmute one in Studio Pro and it comes back ticked the next time you pick the song.",
    "Edited tracks are marked in the track list (\"edited in the song (2 clips)\") and on their card in the report.",
    "Files in the Media folder that no clip uses - an old take, the leftovers of a stem split - are ignored "
    "altogether: they don't appear in the track list and aren't normalized, phrase-leveled or analyzed. The status "
    "line and the report name them.",
    "A file that plays on a track with another name (Bass1.wav on the Bass2 track) is analyzed as that track, "
    "and its card says which file it plays.",
    "Pick the song with <b>Studio Pro song</b> for this; a plain stems folder has no timeline, so the whole files "
    "are used.",
], numbered=False)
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
P("<b>A blend room (optional).</b> Add an FX channel named <b>Blend</b> with a Mixverb. Mix Prep sets it to a "
  "very short room (size 12%, damping 50%, no pre-delay) and sends the band and backing vocals to it at about "
  "-16 dB (-18 dB with Space on Dry, a little more for parts placed further back). Kick, bass, lead vocal, room "
  "and overhead mics, pads and strings beds get no send. It isn't meant to be heard as reverb: mute it and the "
  "parts sound a little more separate, like overdubs; unmute it and they sit in one space. Its send doesn't "
  "move with the song. Reverb A and B still set the size and the tails.")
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
                "and a low shelf where it overlaps them. Bass is matched to the kick and ducked by it. The <b>Kick duck</b> setting (Balance tab) picks how: <b>Pro EQ (low end only)</b>, the default, is the "
                "kick key trick - a Pro EQ dynamic band on the bass at the kick's note (about 45-100 Hz, Q 1.4), keyed "
                "from the kick, dipping about 2 dB on each hit (1.5 dB on Light, 2.5 dB on Punchy). Only the boom "
                "steps aside; the pick and note definition aren't touched, and it gives the bass a rhythmic pulse "
                "that suits some songs more than others. Static fixes share that Pro EQ. <b>Compressor (whole "
                "bass)</b> ducks the whole bass instead, smoother and less rhythmic: 2:1, attack 1 ms, a release "
                "that follows the kick's ring (50-150 ms), about 1-1.5 dB per hit (Pro EQ mode also falls back to "
                "this when the bass's Pro EQ already has a dynamic band of its own). <b>Off</b> leaves kick and "
                "bass to the EQ alone. Its sidechain filter passes only 30-150 Hz (40-120 Hz when the key is a full drum mix), so only the kick's low end triggers it. More than that and the bass loses its body. Kick loses some "
                "'cardboard' around 400 Hz, bass some mud around 250 Hz (not on already-processed drums)."],
    ["Spectral management", "After Dave Moulton: the most important parts claim the octaves they're boosted in. "
                            "When the mix needs a lift in the mids or presence, the lead and other front parts get "
                            "it first, and a less important sustained part doesn't add a boost in the same octave "
                            "(it would mask the part in front). Drums and other short, percussive parts can share an "
                            "octave with a sustained part, because they don't mask each other the same way. Other "
                            "boosts that would collide move to the next octave over."],
    ["Compressor limits", "Also after Moulton: ratios stay at 5:1 or less, and every compressor with an attack "
                          "under 50 ms gets a release of at least 50 ms, so the compressor doesn't follow the "
                          "waveform itself and add low-frequency distortion."],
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
  "--reference FILE, --normalize, --protect \"Lead Vox,AG\" (the Primary parts), --restore (put the originals back), --finetune EXPORT (with --song). "
  "Without a track list, the default roles, pans and depths are used.", small)

doc = SimpleDocTemplate(OUT, pagesize=letter, leftMargin=0.9 * inch, rightMargin=0.9 * inch,
                        topMargin=0.85 * inch, bottomMargin=0.85 * inch, title=f"Mix Prep {VERSION} User Guide",
                        author="Mix Prep")
doc.build(S, onFirstPage=lambda c, d: None, onLaterPages=footer)
print("ok")
