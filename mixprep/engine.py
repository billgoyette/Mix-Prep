"""Run the whole job: analyze a folder of stems and write the mix script (and optionally a Studio Pro song)."""
import os

from .analysis import analyse_folder
from .audio_io import list_audio_files
from .output import write_all
from .strategy import build_plan


def run(folder, settings, progress=None, overrides=None, song=None):
    if song and not folder:
        folder = os.path.join(os.path.dirname(song), "Media")
    files = list_audio_files(folder)
    if not files:
        raise RuntimeError("No audio files found in that folder (WAV works best).")
    result = analyse_folder(folder, files, progress, overrides)
    if progress:
        progress("Building the mix strategy", 0.95)
    plan = build_plan(result, settings)
    if song:
        from .songwriter import apply_to_song
        if progress:
            progress("Writing the Studio Pro song", 0.97)
        plan["song_result"] = apply_to_song(song, plan)
    out, report = write_all(plan, folder, progress)
    if progress:
        progress(f"Done: {len(files)} tracks. Script written to {out}", 1.0)
    return out, report, plan
