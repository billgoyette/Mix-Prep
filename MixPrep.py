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
from mixprep.color import TRACK_COLOR
from mixprep.strategy import (THIN, COLOR, COLOR_WHEN, AUTOMATION, SEND_AUTO, DEFAULTS, DELAYS, DRUM_SOURCES, LIVE_ROLES, TRACKED, DYNAMICS, FEELS, MASTER, PANNING, SPACES,
                              STYLES, VOCALS, is_premaster, master_target)

FIELDS = [
    ("style", "Musical style", STYLES),
    ("dynamics", "Dynamics", DYNAMICS),
    ("feel", "Feel", FEELS),
    ("vocal", "Vocal position", VOCALS),
    ("panning", "Panning strategy", PANNING),
    ("space", "Depth / ambience", SPACES),
    ("delay", "Delay use", DELAYS),
    ("mix_style", "Mix style (tonal target)", MIX_STYLE_CHOICES),
    ("automation", "Volume automation", AUTOMATION),
    ("send_auto", "Send automation", SEND_AUTO),
    ("master", "Master for streaming", MASTER),
    ("drums", "Drum tracks", DRUM_SOURCES),
    ("tracked_comp", "Pre-processed tracks", TRACKED),
    ("color", "Color (exciter, bass grit, double)", COLOR),
    ("color_when", "Color comes in", COLOR_WHEN),
    ("thin", "Thin the arrangement", THIN),
]


def cli(argv):
    ap = argparse.ArgumentParser(description="Mix Prep " + __version__)
    ap.add_argument("--folder", default=None, help="stems folder (default: the song's Media folder)")
    ap.add_argument("--song", default=None, help="Studio Pro .song to write a Mix Prep copy of")
    for key, label, opts in FIELDS:
        ap.add_argument("--" + key, choices=opts, default=DEFAULTS[key])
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
    ap.add_argument("--protect", default="", help="comma-separated track names (file names without extension) to protect")
    ap.add_argument("--reference", default=None, metavar="FILE",
                    help="a finished song whose tone (and, with --master 'Match the reference track', loudness) to aim for")
    ap.add_argument("--no-main-comp", action="store_true", help="leave the Main Compressor as it is")
    ap.add_argument("--no-main-eq", action="store_true", help="leave the Main Pro EQ as it is")
    ap.add_argument("--no-width", action="store_true", help="--finetune: leave the stereo width (Binaural Pan) alone")
    ap.add_argument("--restore", action="store_true", help="put the original (un-normalized) files back and stop")
    ap.add_argument("--finetune", default=None, metavar="EXPORT",
                    help="measure this export of the mix and set the Main makeup in the song's Mix Prep copy")
    a = ap.parse_args(argv)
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
        print(finetune(sc, a.finetune, master_target(a.master, ref), wt, wfrom, premaster=is_premaster(a.master)))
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
    from tkinter import filedialog, messagebox, ttk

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

    # ---- one-time track prep
    prep = ttk.LabelFrame(frm, text="Before analysis (one time)", padding=8)
    prep.grid(in_=body, row=0, column=0, sticky="ew", pady=(4, 0))
    norm = tk.StringVar(value="Off")
    ttk.Label(prep, text="Normalize tracks").grid(row=0, column=0, sticky="w", padx=(0, 6))
    ttk.Combobox(prep, textvariable=norm, values=NORMALIZE, state="readonly", width=16).grid(row=0, column=1, sticky="w")
    ttk.Label(prep, text="rewrites the WAV files (same bit depth and sample rate); originals kept in Mix Prep\\Originals",
              foreground="#777").grid(row=0, column=2, sticky="w", padx=8)

    def restore():
        from mixprep.normalize import restore_originals
        path = folder.get().strip()
        if not path or not os.path.isdir(path):
            return
        if not messagebox.askyesno("Mix Prep", "Put the original (un-normalized) files back in this folder?"):
            return
        done = restore_originals(path)
        status.set(f"Restored {len(done)} original file(s)." if done else "No originals to restore in this folder.")
    ttk.Button(prep, text="Restore originals", command=restore).grid(row=0, column=3, padx=4)

    # ---- settings
    sets = ttk.LabelFrame(frm, text="Mix settings", padding=8)
    sets.grid(in_=body, row=1, column=0, sticky="ew", pady=(8, 4))
    vars_ = {}
    for i, (key, label, opts) in enumerate(FIELDS):
        r_, c_ = divmod(i, 2)
        ttk.Label(sets, text=label).grid(row=r_, column=c_ * 2, sticky="w", padx=(0, 6), pady=3)
        v = tk.StringVar(value=DEFAULTS[key])
        ttk.Combobox(sets, textvariable=v, values=opts, state="readonly", width=18).grid(row=r_, column=c_ * 2 + 1, sticky="w", padx=(0, 18))
        vars_[key] = v
    def load_settings(d):
        for k, v in (d.get("settings") or {}).items():
            if k == "tracked_comp" and v not in TRACKED:      # saved by 0.18.4/0.18.5
                v = "Played parts pre-processed" if str(v).startswith("Yes") else "Raw"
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
    # Mix style follows the musical style unless you pick one; show which target will actually be used
    from mixprep.mixbalance import AUTO
    eff = tk.StringVar()

    refpath = tk.StringVar()

    def show_target(*_):
        ms = vars_["mix_style"].get()
        if refpath.get().strip():
            eff.set("target: reference track " + os.path.basename(refpath.get().strip()))
            return
        eff.set("target: " + (AUTO.get(vars_["style"].get(), "Natural / Americana") if ms.startswith("Auto") else ms))

    def style_changed(*_):
        vars_["mix_style"].set("Auto (from style)")   # a new musical style resets the tonal target to match it
        show_target()
    vars_["style"].trace_add("write", style_changed)
    vars_["mix_style"].trace_add("write", show_target)
    show_target()
    r_ = (len(FIELDS) + 1) // 2
    ttk.Label(sets, textvariable=eff, foreground="#2f6f9f").grid(row=r_, column=3, sticky="w")
    bpm = tk.StringVar()
    ttk.Label(sets, text="Tempo (BPM)").grid(row=r_, column=0, sticky="w", pady=3)
    ttk.Entry(sets, textvariable=bpm, width=8).grid(row=r_, column=1, sticky="w")
    ttk.Label(sets, text="blank = estimate", foreground="#777").grid(row=r_, column=2, sticky="w")
    coarse = tk.BooleanVar(value=False)
    ttk.Checkbutton(sets, text="Coarse pans (L100 · L50 · C · R50 · R100)", variable=coarse).grid(
        row=r_ + 1, column=0, columnspan=3, sticky="w", pady=(4, 0))
    match = tk.IntVar(value=100)
    match_txt = tk.StringVar()
    ttk.Label(sets, text="Match the target").grid(row=r_ + 2, column=0, sticky="w", pady=(6, 0))
    tk.Scale(sets, from_=0, to=100, resolution=5, orient="horizontal", variable=match, showvalue=False,
             length=160).grid(row=r_ + 2, column=1, sticky="w", pady=(6, 0))
    ttk.Label(sets, textvariable=match_txt, foreground="#2f6f9f").grid(row=r_ + 2, column=2, columnspan=2,
                                                                         sticky="w", pady=(6, 0))

    def show_match(*_):
        v = match.get()
        match_txt.set(f"{v}%  " + ("leave the tone alone" if v == 0 else "gentle nudge toward the target" if v <= 40
                                   else "most of the way" if v < 90 else "all the way to the target"))
    match.trace_add("write", show_match)
    show_match()
    from mixprep.vibes import VIBES
    vibef = ttk.Frame(sets)
    vibef.grid(row=r_ + 9, column=0, columnspan=4, sticky="w", pady=(6, 0))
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
    vibe_lbl = ttk.Label(vibef, textvariable=vibe_txt, foreground="#777", wraplength=700)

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
    reff = ttk.Frame(sets)
    reff.grid(row=r_ + 4, column=0, columnspan=4, sticky="ew", pady=(6, 0))
    ttk.Label(reff, text="Reference track").pack(side="left")
    ttk.Entry(reff, textvariable=refpath, width=48).pack(side="left", padx=6)

    def browse_ref():
        p = filedialog.askopenfilename(title="Pick a finished song to aim for",
                                       filetypes=[("Audio", "*.wav *.mp3 *.flac *.aif *.aiff *.ogg *.m4a"),
                                                  ("All", "*.*")])
        if p:
            refpath.set(p)
    ttk.Button(reff, text="Browse…", command=browse_ref).pack(side="left")
    ttk.Button(reff, text="Clear", command=lambda: refpath.set("")).pack(side="left", padx=4)
    ttk.Label(reff, text="optional: its tone replaces the Mix style target", foreground="#777").pack(
        side="left", padx=6)
    refpath.trace_add("write", show_target)
    autof = ttk.Frame(sets)
    autof.grid(row=r_ + 3, column=0, columnspan=4, sticky="w", pady=(4, 0))
    ttk.Label(autof, text="Automation layers:").pack(side="left")
    auto_vars = {k: tk.BooleanVar(value=True) for k in ("auto_rides", "auto_fills", "auto_sections")}
    for k, lab in (("auto_rides", "Rides (loud/soft bits)"), ("auto_fills", "Fills between vocal phrases"),
                   ("auto_sections", "Section shape")):
        ttk.Checkbutton(autof, text=lab, variable=auto_vars[k]).pack(side="left", padx=(8, 0))
    sendf = ttk.Frame(sets)
    sendf.grid(row=r_ + 7, column=0, columnspan=4, sticky="w", pady=(4, 0))
    ttk.Label(sendf, text="Send automation layers:").pack(side="left")
    for k, lab in (("send_space", "Section space (dry/wet)"), ("send_throws", "Delay throws"),
                   ("send_swells", "Reverb swells into breaks")):
        auto_vars[k] = tk.BooleanVar(value=True)
        ttk.Checkbutton(sendf, text=lab, variable=auto_vars[k]).pack(side="left", padx=(8, 0))
    amounts = {}
    from mixprep.sendauto import THROW_WHERE
    thrf = ttk.Frame(sets)
    thrf.grid(row=r_ + 8, column=0, columnspan=4, sticky="w", pady=(4, 0))
    ttk.Label(thrf, text="Delay throws (trailing echoes):").pack(side="left")
    vars_["throw_where"] = tk.StringVar(value=THROW_WHERE[2])
    ttk.Combobox(thrf, textvariable=vars_["throw_where"], values=THROW_WHERE, state="readonly", width=20).pack(
        side="left", padx=(8, 8))
    ttk.Label(thrf, text="amount").pack(side="left")
    amounts["throw_db"] = tk.IntVar(value=6)
    thr_txt = tk.StringVar(value="+6 dB over the baseline")
    tk.Scale(thrf, from_=3, to=12, resolution=1, orient="horizontal", variable=amounts["throw_db"], showvalue=False,
             length=90).pack(side="left", padx=(4, 4))
    ttk.Label(thrf, textvariable=thr_txt, foreground="#2f6f9f", width=22).pack(side="left")
    amounts["throw_db"].trace_add("write", lambda *_a: thr_txt.set(f"+{amounts['throw_db'].get()} dB over the baseline"))
    auto_vars["throw_leads"] = tk.BooleanVar(value=False)
    ttk.Checkbutton(thrf, text="Lead instruments too", variable=auto_vars["throw_leads"]).pack(side="left", padx=(8, 0))
    mainf = ttk.Frame(sets)
    mainf.grid(row=r_ + 5, column=0, columnspan=4, sticky="w", pady=(4, 0))
    ttk.Label(mainf, text="Main bus:").pack(side="left")
    for k, lab in (("main_comp", "Compressor (glue)"), ("main_eq", "Tone EQ"), ("main_width", "Stereo width")):
        auto_vars[k] = tk.BooleanVar(value=True)
        ttk.Checkbutton(mainf, text=lab, variable=auto_vars[k]).pack(side="left", padx=(8, 0))
    ttk.Label(mainf, text="untick to leave that Main insert as you have it", foreground="#777").pack(
        side="left", padx=8)
    amtf = ttk.Frame(sets)
    amtf.grid(row=r_ + 6, column=0, columnspan=4, sticky="w", pady=(6, 0))

    def amount_word(v):
        return ("off" if v == 0 else "very light" if v <= 25 else "light" if v <= 75 else "as planned" if v <= 100
                else "firmer" if v <= 125 else "strong")
    for k, lab in (("eq_amount", "EQ amount"), ("comp_amount", "Compression amount")):
        amounts[k] = tk.IntVar(value=100)
        txt = tk.StringVar()
        ttk.Label(amtf, text=lab).pack(side="left", padx=(0, 4))
        tk.Scale(amtf, from_=0, to=150, resolution=25, orient="horizontal", variable=amounts[k], showvalue=False,
                 length=110).pack(side="left")
        ttk.Label(amtf, textvariable=txt, foreground="#2f6f9f", width=16).pack(side="left", padx=(4, 12))
        amounts[k].trace_add("write", lambda *_a, v=amounts[k], t_=txt: t_.set(f"{v.get()}% {amount_word(v.get())}"))
        txt.set("100% as planned")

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
             "lead_guitar", "steel", "dobro", "mandolin", "banjo", "fiddle", "solo_strings", "harmonica",
             "piano", "electric_piano", "organ", "accordion", "pad", "synth_lead", "strings", "brass", "woodwinds",
             "sax", "fx",
             "other"]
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
                        stereo=m["stereo"], rms_db=m["rms_db"]) for r, m in zip(rows, metas)]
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
        for j, h in enumerate(("Use", "", "File", "Role", "Pan  L ◂ ▸ R", "Depth  Back ◂ ▸ Front", "Protect", "Pre-\nprocessed", "Color", "")):
            ttk.Label(inner, text=h, font=("Segoe UI", 9, "bold")).grid(row=0, column=j, sticky="w", padx=4)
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
            use = tk.BooleanVar(value=True)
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
            ttk.Label(inner, text=note, foreground="#b06000" if "check" in note else "#777").grid(
                row=i, column=9, sticky="w", padx=6)
            idx = len(rows)
            last = {"role": role.get(), "place": place.get()}
            lasts.append(last)
            metas.append(dict(stereo=bool(qs.get("stereo")), rms_db=float(qs.get("rms_db", -60.0)),
                              pan_set=False, place_set=False, panscale=panb, prot=prot, prot_set=False,
                              sq=sq, sq_set=False, col=colv))

            def on_role(_e=None, idx=idx, var=role, last=last):
                follow(idx, 2, last["role"], var.get())
                last["role"] = var.get()
                for r_, m_ in zip(rows, metas):      # the lead vocal is protected unless you say otherwise
                    if not m_["prot_set"]:
                        m_["prot"].set(LABEL_TO_ROLE.get(r_[2].get()) == "lead_vocal")
                    if not m_["sq_set"]:
                        m_["sq"].set(squeeze_default(LABEL_TO_ROLE.get(r_[2].get())))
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
                    "Pan and place are filled in from the roles; change any you like, then analyze.")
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
            if "use" in t:
                r[1].set(bool(t["use"]))
            if "protect" in t:
                m["prot"].set(bool(t["protect"]))
                m["prot_set"] = True
            if "squeezed" in t:
                m["sq"].set(bool(t["squeezed"]))
                m["sq_set"] = True
            if t.get("color") in TRACK_COLOR:
                m["col"].set(t["color"])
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
                                squeezed=bool(m["sq"].get()), color=m["col"].get())
                     for (name, use, role, pan, place), m in zip(rows, metas)}
        settings["normalize"] = norm.get()
        rp = refpath.get().strip()
        if rp and not os.path.isfile(rp):
            messagebox.showerror("Mix Prep", f"Can't find the reference track:\n{rp}")
            return
        settings["reference_path"] = rp or None
        if norm.get() != "Off" and not os.environ.get("MIXPREP_SELFTEST"):
            n_wav = sum(1 for r in rows if r[1].get() and r[0].lower().endswith((".wav", ".wave")))
            if not messagebox.askyesno(
                    "Mix Prep", f"Normalize to {norm.get()} rewrites up to {n_wav} WAV files in\n{path}\n\n"
                                "The originals are copied to Mix Prep\\Originals first, and files already at level "
                                "are left alone. Your original song will play the new levels too.\n\n"
                                "Close the song in Studio Pro first. Go ahead?"):
                return
        if snap_state.get("name"):
            settings["snapshot"] = snap_state["name"]
            settings["snapshot_notes"] = snap_state.get("notes", "")
        mem = current_memory()
        _save_json(song_memory_path(path), mem)
        _save_json(SETTINGS_FILE, dict(settings=mem["settings"], coarse=mem["coarse"], match=mem["match"],
                                       auto=mem["auto"], amounts=mem["amounts"], folded=bool(folded.get()),
                                       tracks_hidden=bool(tracks_hidden.get())))
        go.state(["disabled"])
        prog["value"] = 0
        status.set("Starting…")
        sp = song.get().strip() or None
        if sp and not os.path.isfile(sp):
            messagebox.showwarning("Mix Prep", "That song file doesn't exist.")
            go.state(["!disabled"])
            return
        threading.Thread(target=work, args=(settings, path, overrides, sp), daemon=True).start()

    def current_memory():
        """Everything you set for this song - the same record is remembered per song and saved in snapshots."""
        return dict(settings={k: v.get() for k, v in vars_.items()}, bpm=bpm.get().strip(), coarse=bool(coarse.get()),
                   match=int(match.get()), auto={k: bool(v.get()) for k, v in auto_vars.items()},
                   amounts={k: int(v.get()) for k, v in amounts.items()},
                   normalize=norm.get(), reference=refpath.get().strip(),
                   tracks={r[0]: dict(use=bool(r[1].get()), role=LABEL_TO_ROLE.get(r[2].get()), pan=r[3].get(),
                                      place=r[4].get(), pan_set=m["pan_set"], place_set=m["place_set"],
                                      **({"protect": bool(m["prot"].get())} if m["prot_set"] else {}),
                                      **({"squeezed": bool(m["sq"].get())} if m["sq_set"] else {}),
                                      color=m["col"].get())
                           for r, m in zip(rows, metas)})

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
                q.put(("p", msg, 1.0))
            except Exception as e:
                q.put(("err", f"Fine-tune failed: {e}", None))
        threading.Thread(target=job, daemon=True).start()
    ttk.Button(btns, text="Fine-tune master from an export…", command=finetune_master).pack(side="left", padx=4)
    go = ttk.Button(btns, text="Analyze and write script", command=start)
    go.pack(side="left", padx=4)
    folder.trace_add("write", lambda *a: None)
    load_settings(_load_json(SETTINGS_FILE))
    folded.set(bool(_load_json(SETTINGS_FILE).get("folded", False)))
    apply_fold(save=False)
    tracks_hidden.set(bool(_load_json(SETTINGS_FILE).get("tracks_hidden", False)))
    apply_tracks(save=False)
    # ---- snapshots: save the current settings (and the latest report) with a name and notes, recall them later
    snap_state = {}
    snapf = ttk.LabelFrame(frm, text="Snapshots - keep a version you like, with notes, and recall it later", padding=6)
    snapf.grid(row=10, column=0, columnspan=3, sticky="ew", pady=(8, 0))
    snapf.columnconfigure(3, weight=1)
    snap_name, snap_note, snap_pick, snap_info = tk.StringVar(), tk.StringVar(), tk.StringVar(), tk.StringVar()

    def snap_dir():
        p = folder.get().strip()
        return os.path.join(os.path.dirname(song_memory_path(p)), "Snapshots") if p else None

    def snap_list():
        d = snap_dir()
        if not d or not os.path.isdir(d):
            return []
        items = []
        for f in os.listdir(d):
            if f.lower().endswith(".json"):
                j = _load_json(os.path.join(d, f))
                items.append((j.get("saved", ""), j.get("name") or f[:-5]))
        return [n for _, n in sorted(items, reverse=True)]       # newest first

    def refresh_snaps(*_):
        names = snap_list()
        snap_cb.configure(values=names)
        if snap_pick.get() not in names:
            snap_pick.set(names[0] if names else "")
        show_snap()

    def snap_file(name):
        safe = "".join(c if c.isalnum() or c in " -_." else "_" for c in name).strip() or "snapshot"
        return os.path.join(snap_dir(), safe + ".json")

    def show_snap(*_):
        n_ = snap_pick.get()
        if not n_ or not snap_dir():
            snap_info.set("No snapshots for this song yet." if snap_dir() else "")
            return
        j = _load_json(snap_file(n_))
        snap_info.set(f"{j.get('saved', '')[:16].replace('T', ' ')} · v{j.get('version', '?')} · {j.get('notes', '')}")

    def save_snapshot():
        import datetime
        import shutil
        if not snap_dir() or not rows:
            messagebox.showinfo("Mix Prep", "Pick the song (or stems folder) first.")
            return
        name = snap_name.get().strip()
        if not name:
            messagebox.showinfo("Mix Prep", "Give the snapshot a name, for example 'Light dynamics, color heavy'.")
            return
        os.makedirs(snap_dir(), exist_ok=True)
        f = snap_file(name)
        if os.path.exists(f) and not messagebox.askyesno("Mix Prep", f"Replace the snapshot '{name}'?"):
            return
        mem = current_memory()
        mem.update(name=name, notes=snap_note.get().strip(), version=__version__,
                   saved=datetime.datetime.now().isoformat(timespec="seconds"))
        _save_json(f, mem)
        rep = os.path.join(os.path.dirname(song_memory_path(folder.get().strip())), "Mix Script.html")
        if os.path.isfile(rep):              # keep the latest report beside it, to compare later
            try:
                shutil.copy2(rep, f[:-5] + " - Mix Script.html")
            except OSError:
                pass
        snap_state.update(name=name, notes=mem["notes"])
        snap_pick.set(name)
        refresh_snaps()
        status.set(f"Saved snapshot '{name}'" + (" with the latest report." if os.path.isfile(rep) else "."))

    def load_snapshot():
        n_ = snap_pick.get()
        if not n_:
            return
        j = _load_json(snap_file(n_))
        if not j:
            messagebox.showerror("Mix Prep", f"Can't read the snapshot '{n_}'.")
            return
        load_settings(j)
        norm.set(j.get("normalize") or "Off")
        refpath.set(j.get("reference") or "")
        remembered.clear()
        remembered.update(j)
        restore_tracks()
        apply_defaults()
        snap_name.set(n_)
        snap_note.set(j.get("notes", ""))
        snap_state.update(name=n_, notes=j.get("notes", ""))
        status.set(f"Loaded snapshot '{n_}'. Click Analyze to run it - the same settings give the same mix.")

    ttk.Label(snapf, text="Name").grid(row=0, column=0, sticky="w")
    ttk.Entry(snapf, textvariable=snap_name, width=26).grid(row=0, column=1, sticky="w", padx=4)
    ttk.Label(snapf, text="Notes").grid(row=0, column=2, sticky="w")
    ttk.Entry(snapf, textvariable=snap_note).grid(row=0, column=3, sticky="ew", padx=4)
    ttk.Button(snapf, text="Save snapshot", command=save_snapshot).grid(row=0, column=4, padx=4)
    ttk.Label(snapf, text="Saved").grid(row=1, column=0, sticky="w", pady=(4, 0))
    snap_cb = ttk.Combobox(snapf, textvariable=snap_pick, state="readonly", width=24)
    snap_cb.grid(row=1, column=1, sticky="w", padx=4, pady=(4, 0))
    snap_cb.bind("<<ComboboxSelected>>", show_snap)
    ttk.Label(snapf, textvariable=snap_info, foreground="#555").grid(row=1, column=2, columnspan=2, sticky="w",
                                                                     pady=(4, 0))
    ttk.Button(snapf, text="Load snapshot", command=load_snapshot).grid(row=1, column=4, padx=4, pady=(4, 0))
    folder.trace_add("write", refresh_snaps)
    # a change of any setting after a load means the run is no longer that snapshot
    for _v in list(vars_.values()):
        _v.trace_add("write", lambda *a: snap_state.clear())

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
            vars_["mix_style"].set("60s (Motown / Beatles, plate and chamber)")
            use_vibe()
            vars_["thin"].set("Gentle")
            snap_name.set("Selftest")
            snap_note.set("built by CI")
            save_snapshot()
            vars_["thin"].set("Off")
            load_snapshot()                           # back to Gentle, and the run is marked with the snapshot
            assert vars_["thin"].get() == "Gentle", "snapshot did not restore the settings"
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
