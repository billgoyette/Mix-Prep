from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
                                ListFlowable, ListItem, KeepTogether, CondPageBreak)

import os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Mix-Prep-User-Guide.pdf")
VERSION = "0.15"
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
    ["Dynamics", "Natural, Balanced, Controlled, Punchy",
     "How much compression. Natural leaves already-even parts alone; Controlled holds levels tighter; "
     "Punchy keeps attacks."],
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
    ["Note", "<i>stereo</i> for stereo files; <i>by sound - check</i> when the role was guessed from the "
             "audio rather than the name."],
], [1.1, 5.5])
P("Changing the role or depth of one row of a numbered set (BGV 1, BGV 2...) carries down to the rows "
  "below it that still had the old value, so a whole stack can be set at once. Sliders you haven't touched keep following the Panning strategy and "
  "the roles.")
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

P("8. How it builds the mix", h1)
P("You don't need to know this to use Mix Prep, but it helps when reading the report.")
table([
    ["Stage", "What happens"],
    ["Chain per track", "HPF, Comp 1, EQ, Comp 2, Transient / Sibilance / Harshness, Mod FX, Delay, Reverb, "
                        "Pan, Level. HPF, gate, Comp 1 and EQ live in the Fat Channel."],
    ["Low end", "Only kick and bass own the lows. Everything else gets as much high-pass as it can take, "
                "and a low shelf where it overlaps them. Bass is matched to the kick and ducked by it "
                "(sidechain on the bass Compressor). Kick loses some 'cardboard' around 400 Hz, bass some "
                "mud around 250 Hz."],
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
                 "ceiling for loudness previews."],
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
    ["Mix balance", "Blue line: the predicted mix. Dashed: the target. Orange dotted: the tracks alone, "
                    "before the Main EQ. Below it, the tone moves and the Main EQ settings. If a band still "
                    "misses, it says so."],
    ["Volume automation", "Each track's automation range and change times, and ideas to thin crowded sections."],
    ["Fit in time", "Stack and lead-clearance moves, and <b>Moments to check</b>: big jumps (entries after "
                    "stops, stacks coming in). Listen to those spots first."],
    ["Mono check", "Parts that lose level folded to mono (phones, store speakers) and what to do."],
    ["Master bus", "Glue compressor and limiter settings."],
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
    "Bypass the Main Limiter when you export for mastering, so the mastering stage gets the headroom.",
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
P("Other options: --folder, --dynamics, --feel, --vocal, --panning, --space, --delay, --automation. Without a track "
  "list, the default roles, pans and depths are used.", small)

doc = SimpleDocTemplate(OUT, pagesize=letter, leftMargin=0.9 * inch, rightMargin=0.9 * inch,
                        topMargin=0.85 * inch, bottomMargin=0.85 * inch, title="Mix Prep User Guide",
                        author="Mix Prep")
doc.build(S, onFirstPage=lambda c, d: None, onLaterPages=footer)
print("ok")
