# Mix Prep

Point it at a folder of edited, normalized stems. It analyzes every track against the others and writes a
starting-point mix script, plus a Fat Channel XT preset for each track that loads in Fender Studio Pro.

## Run it
- **Windows app:** push this folder to GitHub; the Actions workflow builds `MixPrep.exe`
  (Actions tab → latest run → Artifacts → MixPrep-windows).
- **With Python:** install Python 3.11+ from python.org (tick "Add to PATH"), then double-click `Run Mix Prep.bat`.
- **Command line:** `python MixPrep.py --folder "D:\Songs\Song\Stems" --style Country --space Room --delay Rhythmic`

## Settings
Style · Dynamics · Feel · Vocal position · Panning strategy · Depth/ambience · Delay use · Tempo (blank = estimate)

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
