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
from mixprep.strategy import DEFAULTS, DELAYS, DYNAMICS, FEELS, PANNING, SPACES, STYLES, VOCALS

FIELDS = [
    ("style", "Musical style", STYLES),
    ("dynamics", "Dynamics", DYNAMICS),
    ("feel", "Feel", FEELS),
    ("vocal", "Vocal position", VOCALS),
    ("panning", "Panning strategy", PANNING),
    ("space", "Depth / ambience", SPACES),
    ("delay", "Delay use", DELAYS),
]


def cli(argv):
    ap = argparse.ArgumentParser(description="Mix Prep " + __version__)
    ap.add_argument("--folder", required=True)
    for key, label, opts in FIELDS:
        ap.add_argument("--" + key, choices=opts, default=DEFAULTS[key])
    ap.add_argument("--bpm", type=float, default=None)
    a = ap.parse_args(argv)
    settings = {k: getattr(a, k) for k, _, _ in FIELDS}
    settings["bpm"] = a.bpm
    out, report, _ = run(a.folder, settings, lambda msg, frac: print(f"[{frac * 100:5.1f}%] {msg}"))
    print("Report:", report)


def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title(f"Mix Prep {__version__}")
    root.minsize(560, 520)
    frm = ttk.Frame(root, padding=16)
    frm.pack(fill="both", expand=True)
    frm.columnconfigure(1, weight=1)

    ttk.Label(frm, text="Mix Prep", font=("Segoe UI", 16, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(frm, text="Point to a folder of edited, normalized stems. Mix Prep compares them and writes a "
                        "starting-point mix script plus a Fat Channel preset per track.",
              wraplength=520, foreground="#555").grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 12))

    folder = tk.StringVar()
    ttk.Label(frm, text="Stems folder").grid(row=2, column=0, sticky="w", pady=4)
    ttk.Entry(frm, textvariable=folder).grid(row=2, column=1, sticky="ew", padx=6)
    ttk.Button(frm, text="Browse…", command=lambda: folder.set(filedialog.askdirectory() or folder.get())).grid(row=2, column=2)

    vars_ = {}
    for i, (key, label, opts) in enumerate(FIELDS):
        ttk.Label(frm, text=label).grid(row=3 + i, column=0, sticky="w", pady=4)
        v = tk.StringVar(value=DEFAULTS[key])
        ttk.Combobox(frm, textvariable=v, values=opts, state="readonly", width=24).grid(row=3 + i, column=1, sticky="w", padx=6)
        vars_[key] = v
    r0 = 3 + len(FIELDS)
    bpm = tk.StringVar()
    ttk.Label(frm, text="Tempo (BPM)").grid(row=r0, column=0, sticky="w", pady=4)
    ttk.Entry(frm, textvariable=bpm, width=10).grid(row=r0, column=1, sticky="w", padx=6)
    ttk.Label(frm, text="blank = estimate from the drums", foreground="#777").grid(row=r0, column=1, sticky="e")

    prog = ttk.Progressbar(frm, maximum=1.0)
    prog.grid(row=r0 + 1, column=0, columnspan=3, sticky="ew", pady=(16, 4))
    status = tk.StringVar(value="Ready.")
    ttk.Label(frm, textvariable=status, wraplength=520).grid(row=r0 + 2, column=0, columnspan=3, sticky="w")
    q = queue.Queue()
    state = {"report": None, "out": None}

    def work(settings, path):
        try:
            out, report, _ = run(path, settings, lambda m, f: q.put(("p", m, f)))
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
        settings = {k: v.get() for k, v in vars_.items()}
        try:
            settings["bpm"] = float(bpm.get()) if bpm.get().strip() else None
        except ValueError:
            messagebox.showwarning("Mix Prep", "Tempo should be a number, or blank.")
            return
        go.state(["disabled"])
        prog["value"] = 0
        status.set("Starting…")
        threading.Thread(target=work, args=(settings, path), daemon=True).start()

    btns = ttk.Frame(frm)
    btns.grid(row=r0 + 3, column=0, columnspan=3, sticky="e", pady=(12, 0))
    folder_btn = ttk.Button(btns, text="Open output folder", state="disabled",
                            command=lambda: os.startfile(state["out"]) if hasattr(os, "startfile") else None)
    folder_btn.pack(side="left", padx=4)
    open_btn = ttk.Button(btns, text="Open report", state="disabled",
                          command=lambda: webbrowser.open("file:///" + state["report"].replace("\\", "/")))
    open_btn.pack(side="left", padx=4)
    go = ttk.Button(btns, text="Analyze and write script", command=start)
    go.pack(side="left", padx=4)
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
