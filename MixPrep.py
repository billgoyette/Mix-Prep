"""Mix Prep - point it at a folder of mix-ready stems, get a starting-point mix script.

Run with no arguments for the settings window, or from a command prompt:
    python MixPrep.py --folder "D:\\Songs\\My Song\\Stems" --style Country --space Room
"""
import argparse
import os
import queue
import sys
import threading
import webbrowser

from mixprep import __version__
from mixprep.engine import run
from mixprep.mixbalance import MIX_STYLE_CHOICES
from mixprep.normalize import NORMALIZE
from mixprep.phraselevel import STRENGTHS as PHRASE_LEVEL, TRACKS as PHRASE_TRACKS
from mixprep.color import TRACK_COLOR
from mixprep.vca import VCA_MODES
from mixprep.strategy import (APPROACHES, CHECKS, KICK_DUCK, MASK_DIPS, SUPPORT, COLOR, COLOR_WHEN, AUTOMATION, SEND_AUTO, DEFAULTS, DELAYS, REVERB_A, REVERB_B, REVERB_BLEND, DRUM_SOURCES, DRUM_REPAIR, MULTIBAND, VOCAL_CHAINS, LIVE_ROLES, TRACKED, DYNAMICS, FEELS, MASTER, PANNING, SPACES,
                              STYLES, VOCALS, is_premaster, master_target)

FIELDS = [
    ("style", "Musical style", STYLES),
    ("dynamics", "Dynamics", DYNAMICS),
    ("feel", "Feel", FEELS),
    ("vocal", "Vocal position", VOCALS),
    ("panning", "Panning strategy", PANNING),
    ("space", "Depth / ambience", SPACES),
    ("delay", "Delay use", DELAYS),
    ("reverb_a", "Reverb A plays", REVERB_A),
    ("reverb_b", "Reverb B plays", REVERB_B),
    ("reverb_blend", "Blend plays", REVERB_BLEND),
    ("mix_style", "Mix style (tonal target)", MIX_STYLE_CHOICES),
    ("automation", "Volume automation", AUTOMATION),
    ("send_auto", "Send automation", SEND_AUTO),
    ("master", "Master for streaming", MASTER),
    ("drums", "Drum tracks", DRUM_SOURCES),
    ("drum_repair", "Drum mix repair", DRUM_REPAIR),
    ("main_multiband", "Main multiband", MULTIBAND),
    ("vocal_chain", "Vocal chain", VOCAL_CHAINS),
    ("phrase_level", "Phrase leveling", PHRASE_LEVEL),
    ("phrase_tracks", "Phrase leveling on", PHRASE_TRACKS),
    ("tracked_comp", "Pre-processed tracks", TRACKED),
    ("color", "Color (exciter, bass grit, double)", COLOR),
    ("color_when", "Color comes in", COLOR_WHEN),
    ("approach", "Balance approach", APPROACHES),
    ("kick_duck", "Kick duck (bass)", KICK_DUCK),
    ("mask_dips", "Masking dips", MASK_DIPS),
    ("support", "Supporting parts", SUPPORT),
    ("vocal_check", "Vocal space check", CHECKS),
    ("balance_check", "Balance check", CHECKS),
    ("translation", "Car & room test", CHECKS),
    ("vca", "VCA groups", VCA_MODES),
]


def cli(argv):
    ap = argparse.ArgumentParser(description="Mix Prep " + __version__)
    ap.add_argument("--folder", default=None, help="stems folder (default: the song's Media folder)")
    ap.add_argument("--song", default=None, help="Studio Pro .song to write a Mix Prep copy of")
    from mixprep.learnstyle import list_styles
    for key, label, opts in FIELDS:
        ap.add_argument("--" + key, choices=(opts + list_styles()) if key == "style" else opts, default=DEFAULTS[key])
    ap.add_argument("--bpm", type=float, default=None)
    ap.add_argument("--throw-where", default="At most every 4 bars",
                    help="delay throws: 'After every phrase', 'At most every 2 bars', 'At most every 4 bars', 'Section ends only'")
    ap.add_argument("--throw-db", type=int, default=6, help="delay throw size over the send baseline, 3-12 dB")
    ap.add_argument("--throw-leads", action="store_true", help="delay throws on lead instruments too")
    ap.add_argument("--eq-amount", type=int, default=100, help="EQ amount, 0-150 %%")
    ap.add_argument("--comp-amount", type=int, default=100, help="compression amount, 0-150 %%")
    ap.add_argument("--match", type=int, default=100, help="how hard to match the tonal target, 0-100 %%")
    ap.add_argument("--normalize", choices=NORMALIZE, default="Off",
                    help="rewrite the WAVs to this level first (originals kept in Mix Prep/Originals)")
    ap.add_argument("--track-color", default="",
                    help="per-track color, e.g. 'Acoustic_Guitar_1=Exciter + Double,Bass=None' (Auto, None, Exciter, "
                         "Double, Exciter + Double, Grit)")
    ap.add_argument("--squeezed", default="",
                    help="comma-separated pre-processed track names (overrides --tracked_comp per track)")
    ap.add_argument("--protect", "--primary", dest="protect", default="", help="comma-separated track names (file names without extension) to mark Primary (must-hear)")
    ap.add_argument("--reference", default=None, metavar="FILE",
                    help="a finished song whose tone (and, with --master 'Match the reference track', loudness) to aim for")
    ap.add_argument("--no-main-comp", action="store_true", help="leave the Main Compressor as it is")
    ap.add_argument("--no-main-eq", action="store_true", help="leave the Main Pro EQ as it is")
    ap.add_argument("--no-width", action="store_true", help="--finetune: leave the stereo width (Binaural Pan) alone")
    ap.add_argument("--restore", action="store_true", help="put the original (un-normalized) files back and stop")
    ap.add_argument("--finetune", default=None, metavar="EXPORT",
                    help="measure this export of the mix and set the Main makeup in the song's Mix Prep copy")
    ap.add_argument("--learn-style", default=None, metavar="FOLDER",
                    help="learn a style from separated stems: one song's folder, or a folder of song folders "
                         "(with --style-name; --style sets the built-in style it builds on)")
    ap.add_argument("--style-name", default=None, help="name of the learned style (an existing one gets the songs added)")
    ap.add_argument("--measure-vocal", nargs=2, default=None, metavar=("VOCAL", "REST"),
                    help="measure a separated reference (its vocal and everything else, as two files) for Vocal space")
    a = ap.parse_args(argv)
    if a.learn_style:
        from mixprep.learnstyle import learn, summary_lines
        base = a.style if not a.style.endswith(" (learned)") else None
        prof, path, done, failed = learn(a.learn_style, a.style_name or os.path.basename(os.path.normpath(a.learn_style)),
                                         base, progress=lambda m, f: print(m))
        print("\n".join(summary_lines(prof)))
        for f in failed:
            print("  skipped:", f)
        print("Saved:", path)
        return
    if a.measure_vocal:
        from mixprep.vocalspace import measure_separated, text_lines, log_reference
        vs = measure_separated(a.measure_vocal[0], a.measure_vocal[1], dict(style=a.style, vocal=a.vocal))
        print("\n".join(text_lines(vs)).strip())
        print("Logged to", log_reference(a.measure_vocal[0], vs))
        return
    if a.restore:
        from mixprep.normalize import restore_originals
        folder = a.folder or os.path.join(os.path.dirname(a.song), "Media")
        print("Restored:", ", ".join(restore_originals(folder)) or "nothing to restore")
        return
    if a.finetune:
        from mixprep.master import find_song_copy, finetune
        sc = find_song_copy(a.song or "")
        if not sc:
            ap.error("--finetune needs --song (the song you ran Mix Prep on, or its Mix Prep copy)")
        ref = None
        if a.reference:
            from mixprep.reference import measure_reference
            ref = measure_reference(a.reference)
        from mixprep.mixbalance import AUTO
        from mixprep.stereo import width_target
        wt, wfrom = (None, "") if a.no_width else width_target(a.mix_style, AUTO.get(a.style, "Natural / Americana"), ref)
        tgt = master_target(a.master, ref)
        print(finetune(sc, a.finetune, tgt, wt, wfrom, premaster=is_premaster(a.master)))
        from mixprep.health import check, write_html
        from mixprep.learnstyle import resolve
        hc = check(a.finetune, resolve(dict(dynamics=a.dynamics, style=a.style, mix_style=a.mix_style)), tgt, a.reference)
        out_dir = os.path.join(os.path.dirname(os.path.abspath(a.song)), "Mix Prep")
        os.makedirs(out_dir, exist_ok=True)
        print("Export check:", write_html(os.path.join(out_dir, "Export Check.html"), hc, a.finetune))
        for f in hc["findings"]:
            print(f"  {f['area']}: {f['status']} - {f['text']}")
        return
    settings = {k: getattr(a, k) for k, _, _ in FIELDS}
    settings["bpm"] = a.bpm
    settings["match"] = max(0, min(100, a.match))
    settings["eq_amount"] = max(0, min(150, a.eq_amount))
    settings.update(throw_where=a.throw_where, throw_db=max(3, min(12, a.throw_db)), throw_leads=a.throw_leads)
    settings["comp_amount"] = max(0, min(150, a.comp_amount))
    settings["normalize"] = a.normalize
    settings["reference_path"] = a.reference
    settings["main_comp"] = not a.no_main_comp
    settings["main_eq"] = not a.no_main_eq
    if not a.folder and not a.song:
        ap.error("give --folder or --song")
    prot = {x.strip().lower() for x in a.protect.split(",") if x.strip()}
    sqz = {x.strip().lower() for x in a.squeezed.split(",") if x.strip()}
    picks = {}
    for item in a.track_color.split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            picks[k.strip().lower()] = v.strip()
    overrides = None
    if prot or sqz or picks:
        from mixprep.audio_io import list_audio_files
        folder = a.folder or os.path.join(os.path.dirname(a.song), "Media")
        overrides = {}
        for f in list_audio_files(folder):
            stem = os.path.splitext(os.path.basename(f))[0].lower()
            ov = {}
            if stem in prot:
                ov["protect"] = True
            if sqz:
                ov["squeezed"] = stem in sqz
            if stem in picks:
                ov["color"] = picks[stem]
            if ov:
                overrides[os.path.basename(f)] = ov
    out, report, _ = run(a.folder, settings, lambda msg, frac: print(f"[{frac * 100:5.1f}%] {msg}"), overrides, a.song)
    print("Report:", report)


COARSE_PANS = ["L100", "L50", "C", "R50", "R100"]
PAN_CHOICES = ["L100", "L80", "L65", "L50", "L35", "L30", "L20", "L10", "C",
               "R10", "R20", "R30", "R35", "R50", "R65", "R80", "R100", "Auto"]


def pan_to_int(txt):
    if txt in ("", "Auto"):
        return "Auto"
    if txt == "C":
        return 0
    return -int(txt[1:]) if txt[0] == "L" else int(txt[1:])


SETTINGS_FILE = os.path.join(os.path.expanduser("~"), "MixPrep-settings.json")


def _load_json(path):
    import json
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def _save_json(path, data):
    import json
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
    except Exception:
        pass


def song_memory_path(stems_folder):
    norm = os.path.normpath(stems_folder)
    base = os.path.dirname(os.path.abspath(norm)) if os.path.basename(norm).lower() == "media" else norm
    return os.path.join(base, "Mix Prep", "mixprep-settings.json")


def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk

    from mixprep.audio_io import list_audio_files
    from mixprep.roles import LABEL_TO_ROLE, ROLES, base_role, guess_role, side_hint
    from mixprep.strategy import PRIORITY_CHOICES

    root = tk.Tk()
    root.title(f"Mix Prep {__version__}")
    root.geometry("980x860")
    root.minsize(640, 600)
    frm = ttk.Frame(root, padding=14)
    frm.pack(fill="both", expand=True)
    frm.columnconfigure(1, weight=1)

    ttk.Label(frm, text="Mix Prep", font=("Segoe UI", 16, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(frm, text="Pick your Studio Pro song (its Media folder is found for you) or just a stems folder, check each track's "
                        "role, pan and place, then analyze. With a song, Mix Prep also writes a new copy of it with "
                        "every channel's plug-ins, fader, pan and sidechains set.",
              wraplength=900, foreground="#555").grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 10))

    song = tk.StringVar()
    ttk.Label(frm, text="Studio Pro song").grid(row=2, column=0, sticky="w", pady=4)
    ttk.Entry(frm, textvariable=song).grid(row=2, column=1, sticky="ew", padx=6)
    folder = tk.StringVar()
    ttk.Label(frm, text="Stems folder").grid(row=3, column=0, sticky="w", pady=4)
    ttk.Entry(frm, textvariable=folder).grid(row=3, column=1, sticky="ew", padx=6)

    # ---- settings fold: everything above the track list can be folded away to give the tracks the room
    foldbar = ttk.Frame(frm)
    foldbar.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(8, 0))
    body = ttk.Frame(frm)
    body.grid(row=5, column=0, columnspan=3, sticky="ew")
    body.columnconfigure(0, weight=1)
    folded = tk.BooleanVar(value=False)
    fold_btn = ttk.Button(foldbar, width=22)
    fold_btn.pack(side="left")
    summary = tk.StringVar()
    ttk.Label(foldbar, textvariable=summary, foreground="#777").pack(side="left", padx=8)

    def apply_fold(save=True):
        if folded.get():
            body.grid_remove()
            fold_btn.configure(text="▸ Show settings")
            try:
                summary.set(" · ".join(v.get() for k, v in vars_.items() if k in ("style", "dynamics", "mix_style",
                                                                                  "master"))
                            + (f" · reference {os.path.basename(refpath.get())}" if refpath.get().strip() else ""))
            except NameError:
                summary.set("")
        else:
            body.grid()
            fold_btn.configure(text="▾ Hide settings")
            summary.set("")
        if save:
            d = _load_json(SETTINGS_FILE)
            d["folded"] = bool(folded.get())
            _save_json(SETTINGS_FILE, d)
    fold_btn.configure(command=lambda: (folded.set(not folded.get()), apply_fold()))

    # ---- settings, in tabs: each row is label | control | a short hint
    nb = ttk.Notebook(frm)
    nb.grid(in_=body, row=0, column=0, sticky="ew", pady=(4, 4))
    tabs = {}
    for name in ("Style & tone", "Balance", "Space & color", "Automation", "Main & checks"):
        f = ttk.Frame(nb, padding=(10, 8))
        f.columnconfigure(2, weight=1)
        nb.add(f, text=name)
        tabs[name] = f
    HINT = "#777"
    LABELS = {k: lab for k, lab, _ in FIELDS}
    OPTS = {k: o for k, _, o in FIELDS}
    from mixprep.learnstyle import list_styles as _learned
    OPTS["style"] = list(OPTS["style"]) + _learned()
    vars_ = {}
    boxes = {}

    def combo(tab, row, key, hint="", width=26):
        f = tabs[tab]
        ttk.Label(f, text=LABELS[key]).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
        v = tk.StringVar(value=DEFAULTS[key])
        cb = ttk.Combobox(f, textvariable=v, values=OPTS[key], state="readonly", width=width)
        cb.grid(row=row, column=1, sticky="w", pady=3)
        boxes[key] = cb
        if hint:
            ttk.Label(f, text=hint, foreground=HINT).grid(row=row, column=2, sticky="w", padx=10)
        vars_[key] = v
        return v

    def slot(tab, row, label):
        f = tabs[tab]
        if label:
            ttk.Label(f, text=label).grid(row=row, column=0, sticky="nw", padx=(0, 8), pady=3)
        box = ttk.Frame(f)
        box.grid(row=row, column=1, columnspan=2, sticky="w", pady=3)
        return box

    # Style & tone
    combo("Style & tone", 0, "style", "sets the defaults below and the tonal target")

    def learn_style():
        """Learn a style from separated stems: one song's folder, or a folder of song folders."""
        d = filedialog.askdirectory(title="Pick a song's stems folder, or a folder of song folders")
        if not d:
            return
        cur = vars_["style"].get()
        guess = cur[: -len(" (learned)")] if cur.endswith(" (learned)") else ""
        name = simpledialog.askstring("Learn a style", "Name for this style (an existing name adds these songs to it):",
                                      initialvalue=guess, parent=root)
        if not name or not name.strip():
            return
        base = None if cur.endswith(" (learned)") else cur
        status.set(f"Learning the style {name.strip()}…")

        def job():
            try:
                from mixprep.learnstyle import learn, summary_lines
                prof, path, done, failed = learn(d, name.strip(), base, progress=lambda m, f: q.put(("p", m, f)))
                msg = " ".join(x.strip() for x in summary_lines(prof)) + f" - saved as {os.path.basename(path)}"
                if failed:
                    msg += f" ({len(failed)} folder(s) skipped: {'; '.join(failed)[:200]})"
                q.put(("styles", msg, prof["name"] + " (learned)"))
            except Exception as e:
                q.put(("err", f"Learning the style failed: {e}", None))
        threading.Thread(target=job, daemon=True).start()
    ttk.Button(tabs["Style & tone"], text="Learn a style from stems…", command=learn_style).grid(
        row=0, column=3, sticky="w", padx=6)
    combo("Style & tone", 1, "mix_style")
    eff = tk.StringVar()
    ttk.Label(tabs["Style & tone"], textvariable=eff, foreground="#2f6f9f").grid(row=1, column=2, sticky="w", padx=10)
    vibef = slot("Style & tone", 2, "")
    refpath = tk.StringVar()
    reff = slot("Style & tone", 3, "Reference track")
    ttk.Entry(reff, textvariable=refpath, width=44).pack(side="left")

    def browse_ref():
        p = filedialog.askopenfilename(title="Pick a finished song to aim for",
                                       filetypes=[("Audio", "*.wav *.mp3 *.flac *.aif *.aiff *.ogg *.m4a"),
                                                  ("All", "*.*")])
        if p:
            refpath.set(p)
    ttk.Button(reff, text="Browse…", command=browse_ref).pack(side="left", padx=(6, 0))
    ttk.Button(reff, text="Clear", command=lambda: refpath.set("")).pack(side="left", padx=4)
    ttk.Label(reff, text="optional: its tone replaces the target", foreground=HINT).pack(side="left", padx=6)
    match = tk.IntVar(value=100)
    match_txt = tk.StringVar()
    mf = slot("Style & tone", 4, "Match the target")
    tk.Scale(mf, from_=0, to=100, resolution=5, orient="horizontal", variable=match, showvalue=False,
             length=160).pack(side="left")
    ttk.Label(mf, textvariable=match_txt, foreground="#2f6f9f").pack(side="left", padx=8)
    combo("Style & tone", 5, "feel")
    bpm = tk.StringVar()
    bf = slot("Style & tone", 6, "Tempo (BPM)")
    ttk.Entry(bf, textvariable=bpm, width=8).pack(side="left")
    ttk.Label(bf, text="blank = read from the song, or estimated", foreground=HINT).pack(side="left", padx=8)

    # Balance
    combo("Balance", 9, "approach", "Mono first: balance with everything centred, then pan out and trim")
    combo("Balance", 11, "mask_dips", "how deep parts dip while the vocal or a primary part plays")
    combo("Balance", 10, "kick_duck", "Pro EQ dips only the low end (rhythmic); Compressor ducks the whole bass gently")
    combo("Balance", 0, "vocal", "how far forward the lead vocal sits")
    combo("Balance", 1, "dynamics", "how much compression overall")
    combo("Balance", 12, "support", "the band and beds against the core: Present/Forward hold up on speakers and in a car")
    combo("Balance", 2, "panning")
    coarse = tk.BooleanVar(value=False)
    ttk.Checkbutton(slot("Balance", 3, ""), text="Coarse pans (L100 · L50 · C · R50 · R100)",
                    variable=coarse).pack(side="left")
    combo("Balance", 4, "drums")
    combo("Balance", 8, "drum_repair", "a stereo drum mix (loop, generated kit): EQ and compression toward a finished drum bus")
    combo("Balance", 5, "tracked_comp", "recorded through a compressor? set per track in the list too")
    amounts = {}

    def amount_word(v):
        return ("off" if v == 0 else "very light" if v <= 25 else "light" if v <= 75 else "as planned" if v <= 100
                else "firmer" if v <= 125 else "strong")
    for row, (k, lab) in enumerate((("eq_amount", "EQ amount"), ("comp_amount", "Compression amount")), start=6):
        amounts[k] = tk.IntVar(value=100)
        txt = tk.StringVar(value="100% as planned")
        af = slot("Balance", row, lab)
        tk.Scale(af, from_=0, to=150, resolution=25, orient="horizontal", variable=amounts[k], showvalue=False,
                 length=160).pack(side="left")
        ttk.Label(af, textvariable=txt, foreground="#2f6f9f").pack(side="left", padx=8)
        amounts[k].trace_add("write", lambda *_a, v=amounts[k], t_=txt: t_.set(f"{v.get()}% {amount_word(v.get())}"))

    # Space & color
    combo("Space & color", 0, "space", "Dry · Intimate · Room · Spacious · Big")
    combo("Space & color", 1, "delay")
    combo("Space & color", 2, "color", "exciter, bass grit and doubler sends")
    combo("Space & color", 3, "color_when")
    ttk.Label(tabs["Space & color"], text="Pick the exciter or doubler for single tracks in the track list's "
                                          "Color column.", foreground=HINT).grid(row=4, column=0, columnspan=3,
                                                                                 sticky="w", pady=(6, 0))
    combo("Space & color", 5, "reverb_a", "vocal plate: Mix Prep sets either one")
    combo("Space & color", 6, "reverb_b", "band room: Mixverb set by Mix Prep; Room Reverb as you set it, or picked by vibe")
    combo("Space & color", 8, "vocal_chain", "vocals with Vocal Strip in their inserts: set it beside the stock chain, or let it do the work")
    combo("Space & color", 7, "reverb_blend", "short glue room: same choice")

    # Automation
    combo("Automation", 0, "automation")
    auto_vars = {}
    af = slot("Automation", 1, "Layers")
    for k, lab in (("auto_rides", "Rides (loud/soft bits)"), ("auto_fills", "Fills between vocal phrases"),
                   ("auto_sections", "Section shape")):
        auto_vars[k] = tk.BooleanVar(value=True)
        ttk.Checkbutton(af, text=lab, variable=auto_vars[k]).pack(side="left", padx=(0, 12))
    combo("Automation", 2, "send_auto")
    sf = slot("Automation", 3, "Layers")
    for k, lab in (("send_space", "Section space (dry/wet)"), ("send_throws", "Delay throws"),
                   ("send_swells", "Reverb swells into breaks")):
        auto_vars[k] = tk.BooleanVar(value=True)
        ttk.Checkbutton(sf, text=lab, variable=auto_vars[k]).pack(side="left", padx=(0, 12))
    from mixprep.sendauto import THROW_WHERE
    thrf = slot("Automation", 4, "Delay throws")
    vars_["throw_where"] = tk.StringVar(value=THROW_WHERE[2])
    ttk.Combobox(thrf, textvariable=vars_["throw_where"], values=THROW_WHERE, state="readonly", width=20).pack(
        side="left")
    amounts["throw_db"] = tk.IntVar(value=6)
    thr_txt = tk.StringVar(value="+6 dB over the baseline")
    tk.Scale(thrf, from_=3, to=12, resolution=1, orient="horizontal", variable=amounts["throw_db"], showvalue=False,
             length=90).pack(side="left", padx=(10, 4))
    ttk.Label(thrf, textvariable=thr_txt, foreground="#2f6f9f").pack(side="left")
    amounts["throw_db"].trace_add("write", lambda *_a: thr_txt.set(f"+{amounts['throw_db'].get()} dB over the baseline"))
    auto_vars["throw_leads"] = tk.BooleanVar(value=False)
    ttk.Checkbutton(thrf, text="Lead instruments too", variable=auto_vars["throw_leads"]).pack(side="left", padx=(12, 0))

    # Main & checks
    combo("Main & checks", 0, "master", width=44)
    mainf = slot("Main & checks", 1, "Main bus")
    for k, lab in (("main_comp", "Compressor (glue)"), ("main_eq", "Tone EQ"), ("main_width", "Stereo width")):
        auto_vars[k] = tk.BooleanVar(value=True)
        ttk.Checkbutton(mainf, text=lab, variable=auto_vars[k]).pack(side="left", padx=(0, 12))
    ttk.Label(mainf, text="untick to leave that insert as you have it", foreground=HINT).pack(side="left")
    combo("Main & checks", 8, "main_multiband", "Multiband Dynamics on Main, on each band's peaks: Smooth 2 dB, Medium 4 dB, Firm 6 dB")
    combo("Main & checks", 7, "vca", "By family: a VCA per family (Drums, Acoustics, Banjo & Reso, Strings, Keys & Pads, Vocals...) at 0 dB")
    combo("Main & checks", 2, "vocal_check", "does the vocal float? (report; fixes move the vocal ≤1.5 dB)")
    combo("Main & checks", 3, "balance_check", "buried parts, inversions (report; fixes move faders ≤1.5 dB)")
    combo("Main & checks", 4, "translation", "what fades in a car or a noisy room (fixes raise parts ≤1.5 dB, beds ≤2)")
    ttk.Separator(tabs["Main & checks"]).grid(row=5, column=0, columnspan=3, sticky="ew", pady=8)
    norm = tk.StringVar(value="Off")
    nf = slot("Main & checks", 6, "Normalize tracks")
    ttk.Combobox(nf, textvariable=norm, values=NORMALIZE, state="readonly", width=16).pack(side="left")
    combo("Main & checks", 9, "phrase_level", "even out phrase-to-phrase level in steady passages (rewrites the WAVs, originals kept)")
    combo("Main & checks", 10, "phrase_tracks", "which tracks Phrase leveling works on")

    def restore():
        from mixprep.normalize import restore_originals
        path = folder.get().strip()
        if not path or not os.path.isdir(path):
            return
        if not messagebox.askyesno("Mix Prep", "Put the original (un-normalized) files back in this folder?"):
            return
        done = restore_originals(path)
        status.set(f"Restored {len(done)} original file(s)." if done else "No originals to restore in this folder.")
    ttk.Button(nf, text="Restore originals", command=restore).pack(side="left", padx=8)
    ttk.Label(nf, text="one time: rewrites the WAVs, originals kept in Mix Prep\\Originals",
              foreground=HINT).pack(side="left")

    def load_settings(d):
        for k, v in (d.get("settings") or {}).items():
            if k == "tracked_comp" and v not in TRACKED:      # saved by 0.18.4/0.18.5
                v = "Played parts pre-processed" if str(v).startswith("Yes") else "Raw"
            if k == "style" and v not in OPTS["style"]:
                continue                                       # a learned style that has since been removed
            if k in vars_ and v:
                vars_[k].set(v)
        for k, v in (d.get("amounts") or {}).items():
            if k in amounts:
                try:
                    amounts[k].set(int(v))
                except (TypeError, ValueError):
                    pass
        if d.get("bpm"):
            bpm.set(str(d["bpm"]))
        if "coarse" in d:
            coarse.set(bool(d["coarse"]))
        for k, v in (d.get("auto") or {}).items():
            if k in auto_vars:
                auto_vars[k].set(bool(v))
        if "match" in d:
            try:
                match.set(int(d["match"]))
            except (TypeError, ValueError):
                pass
        if "tab" in d:
            try:
                nb.select(int(d["tab"]))
            except Exception:
                pass
    nb.bind("<<NotebookTabChanged>>", lambda e: (lambda d: (d.update(tab=nb.index(nb.select())),
                                                             _save_json(SETTINGS_FILE, d)))(_load_json(SETTINGS_FILE)))

    # Mix style follows the musical style unless you pick one; show which target will actually be used
    from mixprep.mixbalance import AUTO

    def show_target(*_):
        ms = vars_["mix_style"].get()
        if refpath.get().strip():
            eff.set("target: reference track " + os.path.basename(refpath.get().strip()))
            return
        sv = vars_["style"].get()
        if ms.startswith("Auto") and sv.endswith(" (learned)"):
            eff.set("target: the learned style " + sv[: -len(" (learned)")])
            return
        eff.set("target: " + (AUTO.get(sv, "Natural / Americana") if ms.startswith("Auto") else ms))

    def style_changed(*_):
        vars_["mix_style"].set("Auto (from style)")   # a new musical style resets the tonal target to match it
        show_target()
    vars_["style"].trace_add("write", style_changed)
    vars_["mix_style"].trace_add("write", show_target)
    refpath.trace_add("write", show_target)
    show_target()

    def show_match(*_):
        v = match.get()
        match_txt.set(f"{v}%  " + ("leave the tone alone" if v == 0 else "gentle nudge toward the target" if v <= 40
                                   else "most of the way" if v < 90 else "all the way to the target"))
    match.trace_add("write", show_match)
    show_match()
    from mixprep.vibes import VIBES
    vibe_txt = tk.StringVar()

    def use_vibe():
        v = VIBES.get(vars_["mix_style"].get())
        if not v:
            return
        ms = vars_["mix_style"].get()
        for k, val in v["suggest"].items():
            if k in vars_:
                vars_[k].set(val)
        vars_["mix_style"].set(ms)          # changing Style resets the mix style - keep the vibe
        status.set(f"Using the {ms} settings: " + ", ".join(f"{k} {val}" for k, val in v["suggest"].items()))
    vibe_btn = ttk.Button(vibef, text="Use this vibe's settings", command=use_vibe)
    vibe_lbl = ttk.Label(vibef, textvariable=vibe_txt, foreground=HINT, wraplength=620)

    def show_vibe(*_):
        v = VIBES.get(vars_["mix_style"].get())
        if v:
            vibe_txt.set(f"Vibe: {v['note']}. Its reverbs and delays are set to match. Suggested: "
                         + ", ".join(f"{k} {val}" for k, val in v["suggest"].items()))
            vibe_btn.pack(side="left")
            vibe_lbl.pack(side="left", padx=8)
        else:
            vibe_btn.pack_forget()
            vibe_lbl.pack_forget()
    vars_["mix_style"].trace_add("write", show_vibe)
    show_vibe()

    # ---- track list
    tl = ttk.LabelFrame(frm, text="Tracks", padding=6)
    tl.grid(row=6, column=0, columnspan=3, sticky="nsew", pady=(8, 4))
    tracks_hidden = tk.BooleanVar(value=False)
    trk_btn = ttk.Button(foldbar, width=16)
    trk_btn.pack(side="left", padx=(12, 0))

    def apply_tracks(save=True):
        if tracks_hidden.get():
            tl.grid_remove()
            frm.rowconfigure(6, weight=0)
            trk_btn.configure(text="▸ Show tracks")
        else:
            tl.grid()
            frm.rowconfigure(6, weight=1)
            trk_btn.configure(text="▾ Hide tracks")
        if save:
            d = _load_json(SETTINGS_FILE)
            d["tracks_hidden"] = bool(tracks_hidden.get())
            _save_json(SETTINGS_FILE, d)
    trk_btn.configure(command=lambda: (tracks_hidden.set(not tracks_hidden.get()), apply_tracks()))
    apply_tracks(save=False)
    frm.rowconfigure(6, weight=1)
    canvas = tk.Canvas(tl, highlightthickness=0, height=300)
    sb = ttk.Scrollbar(tl, orient="vertical", command=canvas.yview)
    inner = ttk.Frame(canvas)
    inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=inner, anchor="nw")
    canvas.configure(yscrollcommand=sb.set)
    canvas.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-e.delta / 120), "units"))
    # Windows drop-downs change value on the mouse wheel; make the wheel scroll the list instead
    root.bind_class("TCombobox", "<MouseWheel>", lambda e: (canvas.yview_scroll(int(-e.delta / 120), "units"), "break")[1])
    root.bind_class("Scale", "<MouseWheel>", lambda e: (canvas.yview_scroll(int(-e.delta / 120), "units"), "break")[1])
    ORDER = ["lead_vocal", "bgv", "choir",
             "drums", "kick", "snare", "toms", "hats", "cymbals", "overheads", "room",
             "percussion", "perc_loop", "shaker", "tambourine", "claps",
             "bass", "upright_bass", "synth_bass",
             "acoustic", "acoustic_strum", "acoustic_picked", "electric", "electric_clean", "electric_dist",
             "rubber_bridge", "rubber_bridge_strum", "rubber_bridge_dist",
             "lead_guitar", "steel", "dobro", "mandolin", "banjo", "fiddle", "solo_strings", "harmonica",
             "piano", "electric_piano", "organ", "accordion", "pad", "synth_lead", "strings", "brass", "woodwinds",
             "sax", "fx",
             "other"]
    from mixprep.vca import FAMILY_NAMES, NO_VCA, family_for
    VCA_CHOICES = FAMILY_NAMES + [NO_VCA]

    def vca_guess(rkey, fname):
        """Best guess of the track's VCA group: its family by role (by name if the role says nothing)."""
        return family_for(rkey if rkey and rkey != "other" else None, os.path.splitext(fname)[0]) or NO_VCA
    role_labels = [ROLES[k]["label"] for k in ORDER if k in ROLES] + \
                  [v["label"] for k, v in ROLES.items() if k not in ORDER]
    rows = []
    lasts = []
    metas = []
    playing = {"name": None}

    def stem(name):
        import re as _re
        base = _re.sub(r"\.[A-Za-z0-9]+$", "", name)
        return _re.sub(r"[\s_\-]*\(?\d+\)?$", "", base).strip().lower()

    def pan_text(v):
        v = int(v)
        return "C" if v == 0 else (f"L{-v}" if v < 0 else f"R{v}")

    DEPTH_TEXT = {-2: "Back", -1: "Far", 0: "Normal", 1: "Near", 2: "Front"}
    PLACE_TO_V = {"Back": -2, "Normal": 0, "Front": 2}

    def depth_label(v):
        return "Front" if v >= 1 else "Back" if v <= -1 else "Normal"

    def squeeze_default(role_key):
        """Tracked-comp box default: the usual live-played parts, when 'Recorded through a compressor' is Yes."""
        g = vars_["tracked_comp"].get()
        return g.startswith("All") or (g.startswith("Played") and base_role(role_key) in LIVE_ROLES) or \
            bool(ROLES.get(role_key, {}).get("self_compressed"))

    def on_tracked(*_):
        for r_, m_ in zip(rows, metas):
            if not m_["sq_set"]:
                m_["sq"].set(squeeze_default(LABEL_TO_ROLE.get(r_[2].get())))

    vars_["tracked_comp"].trace_add("write", on_tracked)

    def apply_defaults(*_):
        """Fill in pan and place for every row you haven't set by hand, from roles, style and pan strategy."""
        if not rows:
            return
        from mixprep.strategy import default_pans, default_places
        for m in metas:
            m["panscale"].configure(resolution=50 if coarse.get() else 5)
        if coarse.get():
            for r, m in zip(rows, metas):      # coarse mode: snap hand-set pans too
                if m["pan_set"]:
                    v = int(r[3].get())
                    r[3].set(min((-100, -50, 0, 50, 100), key=lambda c: abs(c - v)))
        entries = [dict(name=os.path.splitext(r[0])[0], role=base_role(LABEL_TO_ROLE.get(r[2].get(), "other")),
                        stereo=m["stereo"], narrow=m.get("narrow", False), rms_db=m["rms_db"])
                   for r, m in zip(rows, metas)]
        pans = default_pans(entries, vars_["panning"].get(), coarse=coarse.get())
        places = default_places(entries, vars_["style"].get())
        for r, m, pv, pl, last in zip(rows, metas, pans, places, lasts):
            if not m["pan_set"]:
                r[3].set(int(pv))
            if not m["place_set"]:
                r[4].set(PLACE_TO_V[pl])
                last["place"] = PLACE_TO_V[pl]

    def follow(idx, col, old, new):
        """Rows below with the same name stem that still had the old value take the new one."""
        if old == new:
            return
        st_ = stem(rows[idx][0])
        for j in range(idx + 1, len(rows)):
            if stem(rows[j][0]) == st_ and rows[j][col].get() == old:
                rows[j][col].set(new)
                lasts[j]["role" if col == 2 else "place"] = new
                if col == 4:
                    metas[j]["place_set"] = True

    def preview(path, btn):
        try:
            import winsound
        except ImportError:
            status.set("Preview plays on Windows only.")
            return
        if playing["name"] == path:
            winsound.PlaySound(None, winsound.SND_PURGE)
            playing["name"] = None
            btn.configure(text="▶")
            return
        for w in inner.winfo_children():
            if getattr(w, "_is_play", False):
                w.configure(text="▶")
        try:
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            playing["name"] = path
            btn.configure(text="■")
        except Exception as e:
            status.set(f"Can't preview {os.path.basename(path)}: {e}")

    def scan(path):
        from mixprep.quickscan import quick_scan
        for w in inner.winfo_children():
            w.destroy()
        rows.clear()
        lasts.clear()
        metas.clear()
        if not path or not os.path.isdir(path):
            return
        files = list_audio_files(path)
        remembered.clear()
        remembered.update(_load_json(song_memory_path(path)))
        if remembered.get("settings"):
            load_settings(remembered)
        norm.set(remembered.get("normalize") or "Off")
        refpath.set(remembered.get("reference") or "")
        # the song's timeline: tracks muted there are left out, edited ones are analyzed as they play
        song_tl = {}
        sp_ = song.get().strip()
        if sp_ and os.path.isfile(sp_):
            try:
                from mixprep.envelope import timeline_events, edited
                song_tl = timeline_events(sp_)
            except Exception:
                song_tl = {}
        for j, h in enumerate(("Use", "", "File", "Role", "Pan  L ◂ ▸ R", "Depth  Back ◂ ▸ Front", "Primary", "Pre-\nprocessed", "Color", "VCA", "")):
            ttk.Label(inner, text=h, font=("Segoe UI", 9, "bold")).grid(row=0, column=j, sticky="w", padx=4)
        from mixprep.processlog import on_timeline
        files, not_used = on_timeline(files, sp_) if song_tl else (files, [])
        # what Mix Prep already did to these files (still unchanged since)
        from mixprep import processlog as _plog
        prior = {}
        for step_, word_ in (("normalize", "normalized"), ("phrase_level", "phrase-leveled")):
            for n_, i_ in _plog.done_before(path, files, step_):
                prior.setdefault(n_, []).append(f"{word_} {i_['date']} ({i_['setting']})")
        for i, fp in enumerate(files, start=1):
            name = os.path.basename(fp)
            status.set(f"Listening to {name} ({i}/{len(files)})…")
            root.update_idletasks()
            try:
                qs = quick_scan(fp)
            except Exception:
                qs = dict(stereo=False, rms_db=-60.0, sound_role=None, sound_why="")
            rkey = guess_role(os.path.splitext(name)[0])
            note = ""
            if rkey == "other" and qs.get("sound_role"):
                rkey = qs["sound_role"]
                note = f"by sound: {qs['sound_why']} - check"
            if qs.get("stereo"):
                note = ("stereo; " + note) if note else "stereo"
            tl = song_tl.get(name.lower()) or song_tl.get(name.lower().replace("_", " "))
            muted = bool(tl) and (tl["muted"] or not any(not c["muted"] for c in tl["clips"]))
            if muted:
                note = "muted in the song - left out"
            elif tl and edited(tl, 1e9 if not tl["clips"] else max(c["offset"] + c["length"] for c in tl["clips"])):
                live = [c for c in tl["clips"] if not c["muted"]]
                note = (f"edited in the song ({len(live)} clip{'s' if len(live) != 1 else ''})"
                        + ("; " + note if note else ""))
            if name in prior:
                note = "; ".join(prior[name]) + ("; " + note if note else "")
            use = tk.BooleanVar(value=not muted)
            role = tk.StringVar(value=ROLES[rkey]["label"])
            pan = tk.IntVar(value=0)
            place = tk.IntVar(value=0)
            pan_lbl = tk.StringVar(value="C")
            dep_lbl = tk.StringVar(value="Normal")
            ttk.Checkbutton(inner, variable=use).grid(row=i, column=0, padx=4)
            pbtn = ttk.Button(inner, text="▶", width=3)
            pbtn._is_play = True
            pbtn.configure(command=lambda fp=fp, b=pbtn: preview(fp, b))
            pbtn.grid(row=i, column=1, padx=2)
            ttk.Label(inner, text=name[:34]).grid(row=i, column=2, sticky="w", padx=4)
            cb = ttk.Combobox(inner, textvariable=role, values=role_labels, state="readonly", width=17,
                              height=min(len(role_labels), 24))
            cb.grid(row=i, column=3, padx=4, pady=1)
            pf = ttk.Frame(inner)
            panb = tk.Scale(pf, from_=-100, to=100, resolution=5, orient="horizontal", variable=pan,
                            showvalue=False, length=120, sliderlength=14, width=12)
            panb.pack(side="left")
            ttk.Label(pf, textvariable=pan_lbl, width=5).pack(side="left", padx=(4, 0))
            pf.grid(row=i, column=4, padx=4)
            df = ttk.Frame(inner)
            pb = tk.Scale(df, from_=-2, to=2, resolution=1, orient="horizontal", variable=place,
                          showvalue=False, length=90, sliderlength=14, width=12)
            pb.pack(side="left")
            ttk.Label(df, textvariable=dep_lbl, width=7).pack(side="left", padx=(4, 0))
            df.grid(row=i, column=5, padx=4)
            pan.trace_add("write", lambda *_a, v=pan, l=pan_lbl: l.set(pan_text(v.get())))
            place.trace_add("write", lambda *_a, v=place, l=dep_lbl: l.set(DEPTH_TEXT.get(int(v.get()), "Normal")))
            prot = tk.BooleanVar(value=(rkey == "lead_vocal"))
            ttk.Checkbutton(inner, variable=prot, command=lambda idx=len(rows): metas[idx].__setitem__(
                "prot_set", True)).grid(row=i, column=6, padx=4)
            sq = tk.BooleanVar(value=squeeze_default(rkey))
            ttk.Checkbutton(inner, variable=sq, command=lambda idx=len(rows): metas[idx].__setitem__(
                "sq_set", True)).grid(row=i, column=7, padx=4)
            colv = tk.StringVar(value="Auto")
            ttk.Combobox(inner, textvariable=colv, values=TRACK_COLOR, state="readonly", width=14).grid(
                row=i, column=8, padx=4)
            vcav = tk.StringVar(value=vca_guess(rkey, name))
            vcb = ttk.Combobox(inner, textvariable=vcav, values=VCA_CHOICES, state="readonly", width=12)
            vcb.grid(row=i, column=9, padx=4)
            vcb.bind("<<ComboboxSelected>>", lambda _e, idx=len(rows): metas[idx].__setitem__("vca_set", True))
            ttk.Label(inner, text=note, foreground="#b06000" if "check" in note else "#777").grid(
                row=i, column=10, sticky="w", padx=6)
            idx = len(rows)
            last = {"role": role.get(), "place": place.get()}
            lasts.append(last)
            metas.append(dict(stereo=bool(qs.get("stereo")), narrow=bool(qs.get("narrow")), rms_db=float(qs.get("rms_db", -60.0)),
                              pan_set=False, place_set=False, panscale=panb, prot=prot, prot_set=False,
                              sq=sq, sq_set=False, col=colv, song_muted=muted, vca=vcav, vca_set=False,
                              fname=name))

            def on_role(_e=None, idx=idx, var=role, last=last):
                follow(idx, 2, last["role"], var.get())
                last["role"] = var.get()
                for r_, m_ in zip(rows, metas):      # the lead vocal is protected unless you say otherwise
                    if not m_["prot_set"]:
                        m_["prot"].set(LABEL_TO_ROLE.get(r_[2].get()) == "lead_vocal")
                    if not m_["sq_set"]:
                        m_["sq"].set(squeeze_default(LABEL_TO_ROLE.get(r_[2].get())))
                    if not m_["vca_set"]:              # the VCA follows the role until you pick one
                        m_["vca"].set(vca_guess(LABEL_TO_ROLE.get(r_[2].get()), m_["fname"]))
                apply_defaults()

            def on_place(_e=None, idx=idx, var=place, last=last):
                if var.get() == last["place"]:
                    return
                metas[idx]["place_set"] = True
                follow(idx, 4, last["place"], var.get())
                last["place"] = var.get()

            def on_pan(_e=None, idx=idx):
                metas[idx]["pan_set"] = True
            cb.bind("<<ComboboxSelected>>", on_role)
            for ev in ("<ButtonRelease-1>", "<KeyRelease>"):
                pb.bind(ev, on_place, add="+")
                panb.bind(ev, on_pan, add="+")
            rows.append((name, use, role, pan, place))
        # only one lead vocal: 'VOX harm L', 'VOX dbl'... become backing vocals, the plainest name stays lead
        from mixprep.roles import resolve_leads
        keys = [LABEL_TO_ROLE.get(r[2].get(), "other") for r in rows]
        fixed = resolve_leads([os.path.splitext(r[0])[0] for r in rows], keys)
        for r, k0, k1, last in zip(rows, keys, fixed, lasts):
            if k0 != k1:
                r[2].set(ROLES[k1]["label"])
                last["role"] = ROLES[k1]["label"]
        restore_tracks()
        apply_defaults()
        n_sound = sum(1 for w in inner.winfo_children() if isinstance(w, ttk.Label) and "by sound" in str(w.cget("text")))
        status.set((f"{len(files)} audio files found. " +
                    (f"{n_sound} role(s) guessed from the sound - check those (▶ to listen). " if n_sound else "") +
                    "Pan and place are filled in from the roles; change any you like, then analyze." +
                    (f" Already done by Mix Prep: {sum(1 for v in prior.values() if any('normalized' in x for x in v))} "
                     f"normalized, {sum(1 for v in prior.values() if any('phrase-leveled' in x for x in v))} "
                     f"phrase-leveled (see the notes) - you'll be asked before they're done again." if prior else "") +
                    (f" {len(not_used)} file(s) in the folder aren't used in the song and are ignored: "
                     f"{', '.join(not_used[:6])}{'...' if len(not_used) > 6 else ''}." if not_used else ""))
                   if files else "No audio files in that folder.")
    remembered = {}

    def restore_tracks():
        """Put back the roles, pans and places you chose last time for this song."""
        tr = remembered.get("tracks") or {}
        for r, m, last in zip(rows, metas, lasts):
            t = tr.get(r[0])
            if not t:
                continue
            if t.get("role") in ROLES:
                r[2].set(ROLES[t["role"]]["label"])
                last["role"] = r[2].get()
            if t.get("pan_set") and t.get("pan") not in (None, ""):
                pv = t["pan"] if isinstance(t["pan"], int) else pan_to_int(str(t["pan"]))
                if pv != "Auto":
                    r[3].set(int(pv))
                    m["pan_set"] = True
            if t.get("place_set") and t.get("place") not in (None, ""):
                dv = t["place"] if isinstance(t["place"], int) else PLACE_TO_V.get(t["place"], 0)
                r[4].set(int(dv))
                last["place"] = int(dv)
                m["place_set"] = True
            if m.get("song_muted"):
                r[1].set(False)                       # muted in the song wins
            elif t.get("song_muted"):
                r[1].set(True)                        # it was left out only because it was muted - now it isn't
            elif "use" in t:
                r[1].set(bool(t["use"]))
            if "protect" in t:
                m["prot"].set(bool(t["protect"]))
                m["prot_set"] = True
            if "squeezed" in t:
                m["sq"].set(bool(t["squeezed"]))
                m["sq_set"] = True
            if t.get("color") in TRACK_COLOR:
                m["col"].set(t["color"])
            if t.get("vca") in VCA_CHOICES:
                m["vca"].set(t["vca"])
                m["vca_set"] = True
            elif not m["vca_set"]:
                m["vca"].set(vca_guess(LABEL_TO_ROLE.get(r[2].get()), r[0]))
    vars_["panning"].trace_add("write", apply_defaults)
    coarse.trace_add("write", apply_defaults)
    vars_["style"].trace_add("write", apply_defaults)

    def browse():
        d = filedialog.askdirectory()
        if d:
            folder.set(d)
            scan(d)
    ttk.Button(frm, text="Browse…", command=browse).grid(row=3, column=2)

    def browse_song():
        f = filedialog.askopenfilename(filetypes=[("Studio Pro song", "*.song")])
        if f:
            song.set(f)
            media = os.path.join(os.path.dirname(f), "Media")
            if os.path.isdir(media):
                folder.set(media)
                scan(media)
    ttk.Button(frm, text="Browse…", command=browse_song).grid(row=2, column=2)

    prog = ttk.Progressbar(frm, maximum=1.0)
    prog.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(10, 4))
    status = tk.StringVar(value="Pick a stems folder.")
    ttk.Label(frm, textvariable=status, wraplength=900).grid(row=8, column=0, columnspan=3, sticky="w")
    q = queue.Queue()
    state = {"report": None, "out": None}

    def work(settings, path, overrides, song_path):
        try:
            out, report, _ = run(path, settings, lambda m, f: q.put(("p", m, f)), overrides, song_path)
            q.put(("done", out, report))
        except Exception as e:  # surface any error in the window
            q.put(("err", str(e), None))

    def poll():
        try:
            while True:
                kind, a, b = q.get_nowait()
                if kind == "p":
                    status.set(a)
                    prog["value"] = b
                elif kind == "done":
                    state["out"], state["report"] = a, b
                    status.set(f"Done. Saved in: {a}")
                    prog["value"] = 1.0
                    go.state(["!disabled"])
                    open_btn.state(["!disabled"])
                    folder_btn.state(["!disabled"])
                    webbrowser.open("file:///" + b.replace("\\", "/"))
                elif kind == "styles":
                    status.set(a)
                    prog["value"] = 1.0
                    boxes["style"]["values"] = [s for s in OPTS["style"] if not s.endswith(" (learned)")] + _learned()
                    vars_["style"].set(b)
                elif kind == "err":
                    status.set("Error: " + a)
                    go.state(["!disabled"])
                    messagebox.showerror("Mix Prep", a)
        except queue.Empty:
            pass
        root.after(150, poll)

    def start():
        path = folder.get().strip()
        if not path or not os.path.isdir(path):
            messagebox.showwarning("Mix Prep", "Choose the folder with your stems first.")
            return
        if not rows:
            scan(path)
        settings = {k: v.get() for k, v in vars_.items()}
        settings["match"] = int(match.get())
        settings.update({k: int(v.get()) for k, v in amounts.items()})
        settings["throw_where"] = vars_["throw_where"].get()
        settings.update({k: bool(v.get()) for k, v in auto_vars.items()})
        try:
            settings["bpm"] = float(bpm.get()) if bpm.get().strip() else None
        except ValueError:
            messagebox.showwarning("Mix Prep", "Tempo should be a number, or blank.")
            return
        overrides = {name: dict(skip=not use.get(), role=LABEL_TO_ROLE.get(role.get()),
                                pan=int(pan.get()), priority=depth_label(int(place.get())),
                                depth=int(place.get()) / 2.0, protect=bool(m["prot"].get()),
                                squeezed=bool(m["sq"].get()), color=m["col"].get(),
                                **({"vca": m["vca"].get()} if m["vca_set"] else {}))
                     for (name, use, role, pan, place), m in zip(rows, metas)}
        settings["normalize"] = norm.get()
        rp = refpath.get().strip()
        if rp and not os.path.isfile(rp):
            messagebox.showerror("Mix Prep", f"Can't find the reference track:\n{rp}")
            return
        settings["reference_path"] = rp or None
        # already done before? say so, and offer to skip those files; then confirm only what will really be rewritten
        from mixprep import processlog
        from mixprep.phraselevel import wanted as _pl_wanted
        used = [os.path.join(path, r[0]) for r in rows if r[1].get() and r[0].lower().endswith((".wav", ".wave"))]
        pl_used = [os.path.join(path, r[0]) for r in rows if r[1].get() and r[0].lower().endswith((".wav", ".wave"))
                   and _pl_wanted(LABEL_TO_ROLE.get(r[2].get()), vars_["phrase_tracks"].get())]
        todo_n = {}
        for step, var, key, label, cand in (("normalize", norm, "normalize_redo", "normalized", used),
                                            ("phrase_level", vars_["phrase_level"], "phrase_redo", "phrase-leveled",
                                             pl_used)):
            settings[key] = False
            if var.get() == "Off":
                continue
            todo_n[step] = len(cand)
            before = processlog.done_before(path, cand, step)
            if not before or os.environ.get("MIXPREP_SELFTEST"):
                continue
            lst = "\n".join(f"  {n}  ({i['setting']}, {i['date']})" for n, i in before[:12])
            more = f"\n  ...and {len(before) - 12} more" if len(before) > 12 else ""
            ans = messagebox.askyesnocancel(
                "Mix Prep", f"{len(before)} of these files were already {label} by Mix Prep and haven't changed "
                            f"since:\n\n{lst}{more}\n\nSkip them?\n\nYes = skip those files (the others are "
                            f"{label} as usual)\nNo = {label.replace('-leveled', '-level').replace('normalized', 'normalize')} "
                            f"them again\nCancel = stop")
            if ans is None:
                return
            settings[key] = not ans
            if ans:
                todo_n[step] = len(cand) - len(before)
        if norm.get() != "Off" and todo_n.get("normalize") and not os.environ.get("MIXPREP_SELFTEST"):
            if not messagebox.askyesno(
                    "Mix Prep", f"Normalize to {norm.get()} rewrites up to {todo_n['normalize']} WAV file(s) in\n{path}\n\n"
                                "The originals are copied to Mix Prep\\Originals first, and files already at level "
                                "are left alone. Your original song will play the new levels too.\n\n"
                                "Close the song in Studio Pro first. Go ahead?"):
                return
        if vars_["phrase_level"].get() != "Off" and todo_n.get("phrase_level") \
                and not os.environ.get("MIXPREP_SELFTEST"):
            if not messagebox.askyesno(
                    "Mix Prep", f"Phrase leveling ({vars_['phrase_level'].get()}, {vars_['phrase_tracks'].get()}) "
                                f"rewrites up to {todo_n['phrase_level']} WAV file(s) in\n{path}\n\nThe originals are "
                                "copied to Mix Prep\\Originals first ('Restore originals' puts them back). Your original "
                                "song will play the leveled files too.\n\nClose the song in Studio Pro first. Go ahead?"):
                return
        mem = dict(settings={k: v.get() for k, v in vars_.items()}, bpm=bpm.get().strip(), coarse=bool(coarse.get()),
                   match=int(match.get()), auto={k: bool(v.get()) for k, v in auto_vars.items()},
                   amounts={k: int(v.get()) for k, v in amounts.items()},
                   normalize=norm.get(), reference=refpath.get().strip(),
                   tracks={r[0]: dict(use=bool(r[1].get()), role=LABEL_TO_ROLE.get(r[2].get()), pan=r[3].get(),
                                      place=r[4].get(), pan_set=m["pan_set"], place_set=m["place_set"],
                                      **({"protect": bool(m["prot"].get())} if m["prot_set"] else {}),
                                      **({"squeezed": bool(m["sq"].get())} if m["sq_set"] else {}),
                                      color=m["col"].get(), song_muted=bool(m.get("song_muted")),
                                      **({"vca": m["vca"].get()} if m["vca_set"] else {}))
                           for r, m in zip(rows, metas)})
        _save_json(song_memory_path(path), mem)
        _save_json(SETTINGS_FILE, dict(settings=mem["settings"], coarse=mem["coarse"], match=mem["match"],
                                       auto=mem["auto"], amounts=mem["amounts"], folded=bool(folded.get()),
                                       tracks_hidden=bool(tracks_hidden.get()), tab=nb.index(nb.select())))
        go.state(["disabled"])
        prog["value"] = 0
        status.set("Starting…")
        sp = song.get().strip() or None
        if sp and not os.path.isfile(sp):
            messagebox.showwarning("Mix Prep", "That song file doesn't exist.")
            go.state(["!disabled"])
            return
        threading.Thread(target=work, args=(settings, path, overrides, sp), daemon=True).start()

    btns = ttk.Frame(frm)
    btns.grid(row=9, column=0, columnspan=3, sticky="e", pady=(10, 0))
    folder_btn = ttk.Button(btns, text="Open output folder", state="disabled",
                            command=lambda: os.startfile(state["out"]) if hasattr(os, "startfile") else None)
    folder_btn.pack(side="left", padx=4)
    open_btn = ttk.Button(btns, text="Open report", state="disabled",
                          command=lambda: webbrowser.open("file:///" + state["report"].replace("\\", "/")))
    open_btn.pack(side="left", padx=4)
    def finetune_master():
        from mixprep.master import find_song_copy, finetune
        sp = song.get().strip()
        sc = find_song_copy(sp) if sp else None
        if not sc:
            messagebox.showinfo("Mix Prep", "Pick the Studio Pro song and run Mix Prep on it first. Then export "
                                            "the mix from the Mix Prep song and come back here: the export is "
                                            "measured for loudness (with Master for streaming on) and stereo width.")
            return
        ex = filedialog.askopenfilename(title="Pick your export of the Mix Prep song",
                                        filetypes=[("Audio", "*.wav *.mp3 *.flac *.aif *.aiff"), ("All", "*.*")])
        if not ex:
            return
        choice, rp = vars_["master"].get(), refpath.get().strip()
        status.set(f"Measuring {os.path.basename(ex)} and setting the master…")

        do_width = auto_vars["main_width"].get()
        ms_, st_ = vars_["mix_style"].get(), vars_["style"].get()
        from mixprep.learnstyle import resolve as _resolve
        try:
            hst = _resolve(dict(dynamics=vars_["dynamics"].get(), style=st_, mix_style=ms_))
        except Exception:
            hst = dict(dynamics=vars_["dynamics"].get(), style=st_, mix_style=ms_)

        def job():
            try:
                from mixprep.mixbalance import AUTO
                from mixprep.stereo import width_target
                ref = None
                if rp:
                    from mixprep.reference import measure_reference
                    ref = measure_reference(rp)
                tgt = master_target(choice, ref)
                wt, wfrom = width_target(ms_, AUTO.get(st_, "Natural / Americana"), ref) if do_width else (None, "")
                r = finetune(sc, ex, tgt, wt, wfrom, premaster=is_premaster(choice))
                msg = f"Export measured {r['export_lufs']} LUFS (true peak {r['export_tp']} dBTP)."
                if r.get("premaster"):
                    pm = r["premaster"]
                    msg += (f" Pre-master: Main fader {pm['main_before']:+.1f} -> {pm['main_after']:+.1f} dB, so the "
                            f"mix lands at {pm['lufs_after']:.1f} LUFS with peaks at {pm['peak_after']:.1f} dBTP "
                            f"(set by the {pm['limited_by']}). Keep the Main Limiter bypassed. {pm['note']}")
                elif tgt is not None:
                    msg += (f" Main Compressor makeup {r['makeup_before']:+.1f} -> {r['makeup_after']:+.1f} dB for "
                            f"{tgt:.0f} LUFS.")
                w = r["width"]
                if wt is not None:
                    msg += (f" Stereo width {w['measured']['width_db']:.1f} dB (correlation "
                            f"{w['measured']['corr']:+.2f}) vs {wt:.1f} dB for {w['target_from']}")
                    msg += (f": Binaural Pan set to {w['set']}%." if w["set"] is not None else ".")
                    if w["notes"]:
                        msg += " " + " ".join(w["notes"])
                msg += f" Saved in {os.path.basename(sc)} - reopen the song and export again. {r['note']}"
                try:       # the export check: measured like a reviewer would, nothing changed
                    from mixprep.health import check, write_html
                    hc = check(ex, hst, tgt, rp or None)
                    hp = write_html(os.path.join(os.path.dirname(song_memory_path(folder.get().strip())),
                                                 "Export Check.html"), hc, ex)
                    n_chk = sum(1 for f in hc["findings"] if f["status"] != "ok")
                    msg += f" Export check: {n_chk} thing{'s' if n_chk != 1 else ''} to look at - see Export Check.html."
                    webbrowser.open("file:///" + hp.replace("\\", "/"))
                except Exception as e:
                    msg += f" (Export check skipped: {e})"
                q.put(("p", msg, 1.0))
            except Exception as e:
                q.put(("err", f"Fine-tune failed: {e}", None))
        threading.Thread(target=job, daemon=True).start()
    ttk.Button(btns, text="Fine-tune master from an export…", command=finetune_master).pack(side="left", padx=4)

    def measure_vocal_ref():
        """Vocal space of a finished record you like: its separated vocal and the rest, as two files."""
        v = filedialog.askopenfilename(title="Pick the reference's separated VOCAL file",
                                       filetypes=[("Audio", "*.wav *.aif *.aiff *.flac *.mp3"), ("All", "*.*")])
        if not v:
            return
        r = filedialog.askopenfilename(title="Now pick the same song's file with EVERYTHING ELSE (no vocal)",
                                       initialdir=os.path.dirname(v),
                                       filetypes=[("Audio", "*.wav *.aif *.aiff *.flac *.mp3"), ("All", "*.*")])
        if not r:
            return
        st_ = dict(style=vars_["style"].get(), vocal=vars_["vocal"].get())
        try:
            from mixprep.learnstyle import resolve as _resolve
            st_ = _resolve(st_)
        except Exception:
            pass
        status.set(f"Measuring the vocal space of {os.path.basename(v)}…")

        def job():
            try:
                from mixprep.vocalspace import measure_separated, text_lines, log_reference
                vs = measure_separated(v, r, st_)
                path = log_reference(v, vs)
                q.put(("p", " ".join(x.strip() for x in text_lines(vs)) + f" (logged in {os.path.basename(path)})", 1.0))
            except Exception as e:
                q.put(("err", f"Vocal space measure failed: {e}", None))
        threading.Thread(target=job, daemon=True).start()
    ttk.Button(btns, text="Measure a reference vocal…", command=measure_vocal_ref).pack(side="left", padx=4)
    go = ttk.Button(btns, text="Analyze and write script", command=start)
    go.pack(side="left", padx=4)
    folder.trace_add("write", lambda *a: None)
    load_settings(_load_json(SETTINGS_FILE))
    folded.set(bool(_load_json(SETTINGS_FILE).get("folded", False)))
    apply_fold(save=False)
    tracks_hidden.set(bool(_load_json(SETTINGS_FILE).get("tracks_hidden", False)))
    apply_tracks(save=False)
    test_dir = os.environ.get("MIXPREP_SELFTEST")      # build check: scan a folder, move sliders, analyze, quit
    if test_dir:
        def _selftest():
            folder.set(test_dir)
            scan(test_dir)
            rows[0][3].set(-35)
            metas[0]["pan_set"] = True
            rows[0][4].set(-1)
            metas[0]["place_set"] = True
            folded.set(True); apply_fold(save=False)      # fold and unfold the settings and the tracks once
            folded.set(False); apply_fold(save=False)
            tracks_hidden.set(True); apply_tracks(save=False)
            tracks_hidden.set(False); apply_tracks(save=False)
            norm.set("-24 dBFS RMS")
            refpath.set(os.environ.get("MIXPREP_REF", ""))
            metas[-1]["prot"].set(True)
            metas[-1]["prot_set"] = True
            metas[0]["sq"].set(True)
            metas[0]["sq_set"] = True
            vars_["master"].set(MASTER[1])
            vars_["send_auto"].set("Normal")
            vars_["vocal_check"].set("Report + gentle fixes")
            vars_["balance_check"].set("Report + gentle fixes")
            vars_["approach"].set("Mono first")
            vars_["kick_duck"].set("Compressor (whole bass)")
            vars_["mask_dips"].set("Mild")
            vars_["translation"].set("Report + gentle fixes")
            vars_["support"].set("Present")
            vars_["vca"].set("By family")
            for k_ in range(len(tabs)):                    # visit every settings tab once
                nb.select(k_)
                root.update_idletasks()
            vars_["mix_style"].set("60s (Motown / Beatles, plate and chamber)")
            use_vibe()
            shot = os.environ.get("MIXPREP_SHOT")
            if shot:
                try:
                    from PIL import ImageGrab
                    root.update()
                    x, y = root.winfo_rootx(), root.winfo_rooty()
                    ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(shot)
                except Exception as e:
                    print("screenshot failed:", e)
            start()

        def _finish():
            if state.get("report") or "Error" in status.get():
                print("SELFTEST", status.get())
                root.destroy()
            else:
                root.after(500, _finish)
        webbrowser.open = lambda *a, **k: None
        root.after(400, _selftest)
        root.after(1500, _finish)
    root.after(150, poll)
    root.mainloop()


if __name__ == "__main__":
    if sys.stdout is None or sys.stderr is None:  # windowed .exe has no console
        sys.stdout = sys.stderr = open(os.devnull, "w")
    if len(sys.argv) > 1:
        try:
            cli(sys.argv[1:])
        except SystemExit:
            raise
        except Exception:
            import traceback
            log = os.path.join(os.path.expanduser("~"), "MixPrep-error.log")
            with open(log, "w", encoding="utf-8") as fh:
                traceback.print_exc(file=fh)
            sys.exit(1)
    else:
        gui()
