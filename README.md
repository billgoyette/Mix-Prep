# Mix Prep

**User guide:** in the [docs folder](docs/) as Mix-Prep-User-Guide-<version>.pdf, and attached to every [release](https://github.com/billgoyette/mix-prep/releases/latest).

Point it at a folder of edited, normalized stems. It analyzes every track against the others and writes a
starting-point mix script, plus a Fat Channel XT preset for each track that loads in Fender Studio Pro.

## Run it
- **Windows app:** push this folder to GitHub; the Actions workflow builds `MixPrep.exe`
  (Actions tab → latest run → Artifacts → MixPrep-windows).
- **With Python:** install Python 3.11+ from python.org (tick "Add to PATH"), then double-click `Run Mix Prep.bat`.
- **Command line:** `python MixPrep.py --folder "D:\Songs\Song\Stems" --style Country --space Room --delay Rhythmic`

## Settings
Style · Dynamics · Feel · Vocal position · Panning strategy · Depth/ambience · Delay use · Tempo (blank = estimate)

## Write straight into a Studio Pro song (new in 0.5)
1. In Studio Pro, load the edited, normalized tracks into a song (normal layout: `Song folder\Song.song`
   + `Song folder\Media\`), name the tracks like the files, and put **Fat Channel, Pro EQ and Compressor**
   on every channel (in that order), plus four FX channels named **ReverbA, ReverbB, DelayA, DelayB**
   (Mixverb on the reverbs, Beat Delay on the delays). No sends needed - Mix Prep adds them. Save.
2. In Mix Prep, pick the **.song** file — the Media folder is found for you. Check the track list, analyze.
3. Mix Prep writes **`<Song> (Mix Prep).song`** beside your song: every channel's Fat Channel, Pro EQ and
   Compressor settings, fader, pan, mic-pair polarity flips and track delays (Inspector "Delay"), sidechains (e.g. Kick → Bass duck), the
   reverb/delay settings (size, damping, pre-delay, tempo-synced delay times) and every track's sends are set.
   Each channel's one Compressor either ducks (sidechained) or glues (Comp 2); unused slots are set neutral. **Your original song is never changed.**
   Reports and preset files go in `Song folder\Mix Prep\`, never inside Media.

## Mix balance and mix styles (new in 0.7)
Mix Prep predicts the tonal balance of the whole mix from the stems at their planned faders and
compares it with a **Mix style** target: **Modern Nashville** (mid-forward, bright, controlled lows),
**Modern Pop** (big lows, scooped mids), **Natural / Americana**, **Classic (70s/80s)** (warmer, softer top)
**Worship**, **Indie Pop**, **Folk** or **Modern Alt Folk** — or *Auto*, picked from the musical style. Where several parts pile up in the same
range (e.g. five keyboard parts at 250-400 Hz) it cuts the supporting parts there, never the lead vocal
and never the kick/bass low end; if the top end runs dark it adds gentle air on vocal, overheads and
acoustic. Since 0.7.1 this is a closed loop: it keeps adjusting octave by octave (low shelves on kick/bass,
build-up cuts, presence and air lifts, and as a last resort a 1 dB fader trim on supporting parts) until the
predicted mix is within about 1 dB of the target, so no master EQ is needed. The report shows the predicted
curve against the target and every move it made.
Panning: Auto = center, unless a part has a partner (two guitars, two keys, toms, BGVs) or an L/R name.
Also in 0.7: about 1 dB less compression per compressor on Balanced, brighter reverbs, and when stems
are quiet the whole mix is shifted down together so no fader goes above +6 (balance unchanged).

## Mono check and master bus (new in 0.8)
- **Mono check:** predicts how much each part's level changes when the mix is folded to mono (constant-power
  pan law): centered parts hold, hard-panned parts drop ~3 dB, stereo tracks whose sides partly cancel drop
  more. The report lists anything that falls apart in mono and what to do (narrow it, check polarity,
  keep its lows mono, pull hard pans in to 70-80).
- **Master bus:** put a **Compressor** on Main in your template and Mix Prep sets it as a gentle glue
  (≈2:1, soft knee, 30 ms attack, tempo-timed release, sidechain low cut 100 Hz, aiming for 1-2 dB of
  reduction). A limiter is suggested only for loudness previews — bypass it when exporting for mastering.
  Mix Prep also flags a reverb sitting on Main, since ReverbA/B sends now handle the space.

## Fit in time (new in 0.11)
The core (lead vocal and everything placed Front) is the bed; every other part has to fit around it in
every moment, not just on average. Mix Prep walks the song in ~40 ms slices and:
- keeps **backing-vocal stacks** ~6 dB under the lead in the moments they sing together (the whole group
  moves together, so the stack's own balance stays);
- keeps the **lead vocal's 1-4 kHz** clear of the supporting parts that play with it, and the **core** on top
  of the supporting parts (trimming the biggest contributors in those moments, Back parts first);
- lists **moments to check**: sudden jumps at starts after stops, stacks entering, big hits - with the time
  and the tracks responsible.

## Track list (0.14)
Every file is listed with its guessed **role**, a **Pan** slider (L100 … C … R100, steps of 5; 50 with
"Coarse pans") and a **Depth** slider (Back · Far · Normal · Near · Front). Untick a file to leave it out.
- **Role:** from the file name; when the name doesn't say, from the sound — those rows are marked
  "by sound — check". **▶** previews a track (Windows).
- **Depth defaults:** lead vocal Front; the band (drums, bass, guitars, keys) Normal; backing vocals, strings,
  pads, organ, room mics, percussion and effects Back.
- **What depth does (the soundstage):** toward the front a part gets up to +3 dB, a little brighter (air shelf)
  and drier, and wins frequency conflicts; toward the back up to -3 dB, a softer top (warmer), more reverb,
  and it yields. Near/Far do half of that.
- **Pan defaults:** from the Panning strategy: stereo tracks, kick, snare, bass and lead vocal centered;
  pairs spread uniformly (vocal stacks L50/R50, guitars L100/R100); two mics of one source share a position.
  Any slider you haven't touched follows the strategy and role.
- **Match the target (0-100 %):** how hard the tone moves push toward the mix-style curve. 100 % goes all
  the way; 50 % goes halfway from the mix as it stands; 0 % leaves the tone alone. Track EQ only nudges
  (+3 / -4 dB at most); the broad remainder goes to a gentle Pro EQ on Main (within ±3 dB).
- Your choices are remembered per song (in its Mix Prep folder), and the settings from your last run.

## Processed drums and Main bus switches (0.18)
- **Drum tracks: Auto-detect / Raw / Already processed.** Processed drums (a printed drum mix, or drum tracks
  peaking near 0 dBFS with < 12 dB peak-to-average) get level, pan, sends and a subsonic low cut only - no
  gate, compression, EQ fixes, balance moves or conflict cuts.
- The kick-keyed bass Compressor's sidechain filter passes 30-150 Hz, or 40-120 Hz when the key is a full
  drum mix, so only the kick's low end triggers it.
- **Main bus: Compressor / Tone EQ** tickboxes. Untick to leave that insert alone; with Master for streaming on,
  an unticked Compressor becomes a 1:1 gain stage into the limiter.

## Reference track (0.17)
Pick a finished song in **Reference track**: its measured octave balance (relative to 1 kHz, quiet intros and
breaks skipped) becomes the tonal target in place of the Mix style; **Match the target** still sets how far to
go. **Master for streaming → Match the reference track** also aims at its loudness (-20 to -7 LUFS).
MP3 / FLAC / OGG references are read without ffmpeg. CLI: `--reference FILE`.

## Normalize, Protect and Master for streaming (0.16)
- **Normalize tracks** (top of the window, one time): rewrites every WAV to **-24 dBFS RMS** (level while
  playing) or **-6 dBFS peak**, never raising a peak past -1 dBFS. Same bit depth, sample rate and metadata;
  the originals go to `Mix Prep/Originals` (**Restore originals** puts them back). Files already at level are
  left alone. Then the mix is planned as before.
- **Protect** (tick per track; lead vocal ticked by default): the must-haves. Never cut, turned down or
  tucked by the automatic rules; in a frequency clash the other part makes room (except the lead vocal, and
  kick/bass in their low end).
- **Master for streaming** (-14 / -16 / -11 LUFS): the Main glue Compressor's makeup drives the Limiter
  (ceiling -1 dB, True Peak, threshold 0). The first pass estimates the level from the stems (+/-2 dB);
  **Fine-tune master from an export** measures an export of the Mix Prep song and sets the makeup exactly.

## How it balances (0.4)
- **Mic pairs** (Kick In/Out, Snare Top/Bottom, Bass DI/Amp, Gtr DI/Cab…) are one instrument: it checks
  polarity and time offset between them and tells you what to flip or delay, and how much low end you get back.
- **Drum kit:** kick and snare hits balanced, toms matched to the snare, overheads set the cymbals,
  room ~5 dB under the overheads.
- **Low end:** only kick and bass live down low — kick gets its thump, bass is dipped there and ducked
  from the kick; everything else gets as much high-pass as it can take without cutting its lowest note.
- **Vocals:** backing vocals together ~6 dB under the lead, spread left/right.
- **Stereo tracks** stay centered; their own width does the spreading.
- **Dynamic EQ** only for real problems (esses, big ringing flare-ups), not small wiggles.

## Stems
WAV works best (16/24/32-bit). Name tracks descriptively — the name decides the role:
`Lead Vox`, `BGV 1`, `Kick`, `Snare`, `OH`, `Bass DI`, `Acoustic L`, `Mando`, `Banjo`, `Lap Steel`,
`Piano`, `B3 Organ`, `Pad`, `Strings`, `Shaker`… Add `L`/`R` to set a side.
All stems should start at the same point (export from bar 1).

## Output (in a `Mix Prep` folder next to the stems)
- `Mix Script.html` — the report: song map, overview, FX channels, conflicts, and a card per track
  in chain order: HPF → Comp 1 → EQ → Comp 2 → Transient/Sibilance/Harshness → Mod FX → Delay → Reverb → Pan → Level
- `Mix Script.txt` — the same as plain text
- `mixscript.json` — machine-readable, for the future Studio Pro "Apply Mix Script" script
- `Fat Channel Presets/MP <track>.preset` — HPF, gate, Comp 1 and EQ already set
- `Compressor Presets/MP <track> - Comp 2.preset` — glue compressor, inserted after Fat Channel
- `Compressor Presets/MP <track> - Duck from <source>.preset` — ducking compressor, inserted last;
  click the plug-in's **Sidechain** button and pick the source track (the report says which)

- `Pro EQ Presets/MP <track> - EQ Fix.preset` — de-essing, dynamic bands for rings/harshness, and any EQ
  moves that didn't fit Fat Channel's four bands
- `Pro EQ Presets/MP <track> - EQ Duck from <source>.preset` — dynamic bands keyed from a lead part;
  set the plug-in's **Sidechain** to that track

Insert order per track: Fat Channel → Compressor (Comp 2) → Pro EQ (Fix) → Pro EQ (Duck from…) → Compressor (Duck).

## Load presets in Studio Pro
Copy them to the folders where Studio Pro keeps your Fat Channel and Compressor presets (where your own
saved presets live), or load them from each plug-in's preset menu.

---
Copyright (c) 2026 Bill Goyette. All rights reserved. See [LICENSE](LICENSE) and
[THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt). Mix Prep is not affiliated with or endorsed by
Fender or PreSonus; Fender and Studio Pro are trademarks of their owners.
