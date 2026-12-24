"""Run the whole job: analyze a folder of stems and write the mix script (and optionally a Studio Pro song)."""
import os

from .analysis import analyse_folder
from .audio_io import list_audio_files
from .output import write_all
from .strategy import build_plan


def run(folder, settings, progress=None, overrides=None, song=None):
    if song and not folder:
        folder = os.path.join(os.path.dirname(song), "Media")
    from .learnstyle import resolve
    settings = resolve(settings)           # a learned style: its base style plus the learned targets
    files = list_audio_files(folder)
    if not files:
        raise RuntimeError("No audio files found in that folder (WAV works best).")
    norm = None
    mode = (settings or {}).get("normalize", "Off")
    if mode and mode != "Off":
        from .normalize import normalize_folder
        skip = {k for k, v in (overrides or {}).items() if v.get("skip")}
        norm = normalize_folder(folder, [f for f in files if os.path.basename(f) not in skip], mode, progress)
    plv = None
    pstr = (settings or {}).get("phrase_level", "Off")
    if pstr and pstr != "Off":
        from .phraselevel import level_folder
        from .roles import guess_role
        skip = {k for k, v in (overrides or {}).items() if v.get("skip")}
        roles = {os.path.basename(f): ((overrides or {}).get(os.path.basename(f), {}).get("role")
                                       or guess_role(os.path.splitext(os.path.basename(f))[0])) for f in files}
        ptr = (settings or {}).get("phrase_tracks", "Vocals")
        plv = dict(strength=pstr, tracks=ptr,
                   files=level_folder(folder, [f for f in files if os.path.basename(f) not in skip], pstr, ptr,
                                      roles, progress))
    rp = (settings or {}).get("reference_path")
    if rp:
        from .reference import measure_reference
        if progress:
            progress(f"Measuring the reference track {os.path.basename(rp)}", 0.01)
        settings = dict(settings, reference=measure_reference(rp))
    arranger, timeline = [], {}
    if song:
        from .envelope import arranger_sections, timeline_events
        arranger = arranger_sections(song)
        timeline = timeline_events(song)       # trims, cut-outs, fades and mutes on the song's timeline
    result = analyse_folder(folder, files, progress, overrides, arranger, timeline)
    if progress:
        progress("Building the mix strategy", 0.95)
    plan = build_plan(result, settings)
    plan["normalize"] = dict(mode=mode, files=norm) if norm is not None else None
    plan["phrase_level"] = plv
    if song:
        from .songwriter import apply_to_song
        if progress:
            progress("Writing the Studio Pro song", 0.97)
        plan["song_result"] = apply_to_song(song, plan)
    out, report = write_all(plan, folder, progress)
    if progress:
        progress(f"Done: {len(files)} tracks. Script written to {out}", 1.0)
    return out, report, plan
