"""Run the whole job: analyze a folder of stems and write the mix script."""
from .analysis import analyse_folder
from .audio_io import list_audio_files
from .output import write_all
from .strategy import build_plan


def run(folder, settings, progress=None, overrides=None):
    files = list_audio_files(folder)
    if not files:
        raise RuntimeError("No audio files found in that folder (WAV works best).")
    result = analyse_folder(folder, files, progress, overrides)
    if progress:
        progress("Building the mix strategy", 0.95)
    plan = build_plan(result, settings)
    out, report = write_all(plan, folder, progress)
    if progress:
        progress(f"Done: {len(files)} tracks. Script written to {out}", 1.0)
    return out, report, plan
