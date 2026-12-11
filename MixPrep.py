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
from mixprep.strategy import DEFAULTS, DELAYS, DYNAMICS, FEELS, PANNING, SPACES, STYLES, VOCALS

FIELDS = [
    ("style", "Musical style", STYLES),
    ("dynamics", "Dynamics", DYNAMICS),
    ("feel", "Feel", FEELS),
    ("vocal", "Vocal position", VOCALS),
    ("panning", "Panning strategy", PANNING),
    ("space", "Depth / ambience", SPACES),
    ("delay", "Delay use", DELAYS),
    ("mix_style", "Mix style (tonal target)", MIX_STYLE_CHOICES),
]


def cli(argv):
    ap = argparse.ArgumentParser(description="Mix Prep " + __version__)
    ap.add_argument("--folder", default=None, help="stems folder (default: the song's Media folder)")
    ap.add_argument("--song", default=None, help="Studio Pro .song to write a Mix Prep copy of")
    for key, label, opts in FIELDS:
        ap.add_argument("--" + key, choices=opts, default=DEFAULTS[key])
    ap.add_argument("--bpm", type=float, default=None)
    a = ap.parse_args(argv)
    settings = {k: getattr(a, k) for k, _, _ in FIELDS}
    settings["bpm"] = a.bpm
    if not a.folder and not a.song:
        ap.error("give --folder or --song")
    out, report, _ = run(a.folder, settings, lambda msg, frac: print(f"[{frac * 100:5.1f}%] {msg}"), None, a.song)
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
    from mixprep.roles import LABEL_TO_ROLE, ROLES, guess_role, side_hint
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

    # ---- settings
    sets = ttk.LabelFrame(frm, text="Mix settings", padding=8)
    sets.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(8, 4))
    vars_ = {}
    for i, (key, label, opts) in enumerate(FIELDS):
        r_, c_ = divmod(i, 2)
        ttk.Label(sets, text=label).grid(row=r_, column=c_ * 2, sticky="w", padx=(0, 6), pady=3)
        v = tk.StringVar(value=DEFAULTS[key])
        ttk.Combobox(sets, textvariable=v, values=opts, state="readonly", width=18).grid(row=r_, column=c_ * 2 + 1, sticky="w", padx=(0, 18))
        vars_[key] = v
    def load_settings(d):
        for k, v in (d.get("settings") or {}).items():
            if k in vars_ and v:
                vars_[k].set(v)
        if d.get("bpm"):
            bpm.set(str(d["bpm"]))
        if "coarse" in d:
            coarse.set(bool(d["coarse"]))
    # Mix style follows the musical style unless you pick one; show which target will actually be used
    from mixprep.mixbalance import AUTO
    eff = tk.StringVar()

    def show_target(*_):
        ms = vars_["mix_style"].get()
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

    # ---- track list
    tl = ttk.LabelFrame(frm, text="Tracks", padding=6)
    tl.grid(row=5, column=0, columnspan=3, sticky="nsew", pady=(8, 4))
    frm.rowconfigure(5, weight=1)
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
    ORDER = ["lead_vocal", "bgv", "choir",
             "kick", "snare", "toms", "hats", "overheads", "room", "drums", "percussion", "shaker", "tambourine",
             "bass",
             "acoustic", "electric", "lead_guitar", "steel", "dobro", "mandolin", "banjo", "fiddle", "harmonica",
             "piano", "organ", "pad", "strings",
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

    def apply_defaults(*_):
        """Fill in pan and place for every row you haven't set by hand, from roles, style and pan strategy."""
        if not rows:
            return
        from mixprep.strategy import default_pans, default_places
        if coarse.get():
            for r, m in zip(rows, metas):      # coarse mode: snap hand-set pans too
                if m["pan_set"]:
                    v = pan_to_int(r[3].get())
                    if v != "Auto":
                        r[3].set(pan_text(min((-100, -50, 0, 50, 100), key=lambda c: abs(c - v))))
        entries = [dict(name=os.path.splitext(r[0])[0], role=LABEL_TO_ROLE.get(r[2].get(), "other"),
                        stereo=m["stereo"], rms_db=m["rms_db"]) for r, m in zip(rows, metas)]
        pans = default_pans(entries, vars_["panning"].get(), coarse=coarse.get())
        choices = COARSE_PANS if coarse.get() else PAN_CHOICES
        for m in metas:
            m["panbox"].configure(values=choices, height=len(choices))
        places = default_places(entries, vars_["style"].get())
        for r, m, pv, pl, last in zip(rows, metas, pans, places, lasts):
            if not m["pan_set"]:
                r[3].set(pan_text(pv))
            if not m["place_set"]:
                r[4].set(pl)
                last["place"] = pl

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
        for j, h in enumerate(("Use", "", "File", "Role", "Pan", "Place", "")):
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
            pan = tk.StringVar(value="C")
            place = tk.StringVar(value="Normal")
            ttk.Checkbutton(inner, variable=use).grid(row=i, column=0, padx=4)
            pbtn = ttk.Button(inner, text="▶", width=3)
            pbtn._is_play = True
            pbtn.configure(command=lambda fp=fp, b=pbtn: preview(fp, b))
            pbtn.grid(row=i, column=1, padx=2)
            ttk.Label(inner, text=name[:34]).grid(row=i, column=2, sticky="w", padx=4)
            cb = ttk.Combobox(inner, textvariable=role, values=role_labels, state="readonly", width=17,
                              height=len(role_labels))
            cb.grid(row=i, column=3, padx=4, pady=1)
            panb = ttk.Combobox(inner, textvariable=pan, values=PAN_CHOICES, state="readonly", width=6,
                                height=len(PAN_CHOICES))
            panb.grid(row=i, column=4, padx=4)
            pb = ttk.Combobox(inner, textvariable=place, values=PRIORITY_CHOICES, state="readonly", width=8)
            pb.grid(row=i, column=5, padx=4)
            ttk.Label(inner, text=note, foreground="#b06000" if "check" in note else "#777").grid(
                row=i, column=6, sticky="w", padx=6)
            idx = len(rows)
            last = {"role": role.get(), "place": place.get()}
            lasts.append(last)
            metas.append(dict(stereo=bool(qs.get("stereo")), rms_db=float(qs.get("rms_db", -60.0)),
                              pan_set=False, place_set=False, panbox=panb))

            def on_role(_e=None, idx=idx, var=role, last=last):
                follow(idx, 2, last["role"], var.get())
                last["role"] = var.get()
                apply_defaults()

            def on_place(_e=None, idx=idx, var=place, last=last):
                metas[idx]["place_set"] = True
                follow(idx, 4, last["place"], var.get())
                last["place"] = var.get()

            def on_pan(_e=None, idx=idx):
                metas[idx]["pan_set"] = True
            cb.bind("<<ComboboxSelected>>", on_role)
            pb.bind("<<ComboboxSelected>>", on_place)
            panb.bind("<<ComboboxSelected>>", on_pan)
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
            if t.get("pan_set") and t.get("pan"):
                r[3].set(t["pan"])
                m["pan_set"] = True
            if t.get("place_set") and t.get("place"):
                r[4].set(t["place"])
                last["place"] = t["place"]
                m["place_set"] = True
            if "use" in t:
                r[1].set(bool(t["use"]))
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
    prog.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(10, 4))
    status = tk.StringVar(value="Pick a stems folder.")
    ttk.Label(frm, textvariable=status, wraplength=900).grid(row=7, column=0, columnspan=3, sticky="w")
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
        try:
            settings["bpm"] = float(bpm.get()) if bpm.get().strip() else None
        except ValueError:
            messagebox.showwarning("Mix Prep", "Tempo should be a number, or blank.")
            return
        overrides = {name: dict(skip=not use.get(), role=LABEL_TO_ROLE.get(role.get()),
                                pan=pan_to_int(pan.get()), priority=place.get())
                     for name, use, role, pan, place in rows}
        mem = dict(settings={k: v.get() for k, v in vars_.items()}, bpm=bpm.get().strip(), coarse=bool(coarse.get()),
                   tracks={r[0]: dict(use=bool(r[1].get()), role=LABEL_TO_ROLE.get(r[2].get()), pan=r[3].get(),
                                      place=r[4].get(), pan_set=m["pan_set"], place_set=m["place_set"])
                           for r, m in zip(rows, metas)})
        _save_json(song_memory_path(path), mem)
        _save_json(SETTINGS_FILE, dict(settings=mem["settings"], coarse=mem["coarse"]))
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
    btns.grid(row=8, column=0, columnspan=3, sticky="e", pady=(10, 0))
    folder_btn = ttk.Button(btns, text="Open output folder", state="disabled",
                            command=lambda: os.startfile(state["out"]) if hasattr(os, "startfile") else None)
    folder_btn.pack(side="left", padx=4)
    open_btn = ttk.Button(btns, text="Open report", state="disabled",
                          command=lambda: webbrowser.open("file:///" + state["report"].replace("\\", "/")))
    open_btn.pack(side="left", padx=4)
    go = ttk.Button(btns, text="Analyze and write script", command=start)
    go.pack(side="left", padx=4)
    folder.trace_add("write", lambda *a: None)
    load_settings(_load_json(SETTINGS_FILE))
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
