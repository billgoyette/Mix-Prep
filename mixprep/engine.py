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
    from . import processlog
    # a file in the Media folder that no clip in the song uses is ignored altogether - not normalized, leveled or
    # analyzed
    files, not_used = processlog.on_timeline(files, song)
    redone = {}
    norm = None
    mode = (settings or {}).get("normalize", "Off")
    if mode and mode != "Off":
        from .normalize import normalize_folder
        skip = {k for k, v in (overrides or {}).items() if v.get("skip")}
        todo = [f for f in files if os.path.basename(f) not in skip]
        before = dict(processlog.done_before(folder, todo, "normalize"))
        if before and not (settings or {}).get("normalize_redo"):
            todo = [f for f in todo if os.path.basename(f) not in before]
        norm = normalize_folder(folder, todo, mode, progress)
        for f in norm:
            if f.get("changed") or "peak_before" in f:          # rewritten, or measured and already at level
                processlog.record(folder, os.path.join(folder, f["file"]), "normalize", mode)
        if before and not (settings or {}).get("normalize_redo"):
            norm += [dict(file=n, gain_db=0.0, changed=False,
                          note=f"already normalized ({i['setting']}, {i['date']}) - skipped") for n, i in before.items()]
        redone["normalize"] = before
    plv = None
    pstr = (settings or {}).get("phrase_level", "Off")
    if pstr and pstr != "Off":
        from .phraselevel import level_folder
        from .roles import guess_role
        skip = {k for k, v in (overrides or {}).items() if v.get("skip")}
        roles = {os.path.basename(f): ((overrides or {}).get(os.path.basename(f), {}).get("role")
                                       or guess_role(os.path.splitext(os.path.basename(f))[0])) for f in files}
        ptr = (settings or {}).get("phrase_tracks", "Vocals")
        todo = [f for f in files if os.path.basename(f) not in skip]
        before = dict(processlog.done_before(folder, todo, "phrase_level"))
        if before and not (settings or {}).get("phrase_redo"):
            todo = [f for f in todo if os.path.basename(f) not in before]
        lv = level_folder(folder, todo, pstr, ptr, roles, progress)
        for f in lv:
            if f.get("changed") or "even already" in f.get("note", ""):
                processlog.record(folder, os.path.join(folder, f["file"]), "phrase_level", pstr)
        if before and not (settings or {}).get("phrase_redo"):
            lv += [dict(file=n, changed=False, note=f"already phrase-leveled ({i['setting']}, {i['date']}) - skipped")
                   for n, i in before.items()]
        plv = dict(strength=pstr, tracks=ptr, files=lv)
        redone["phrase_level"] = before
    cache_cleared = None
    rewrote = any(f.get("changed") for f in (norm or [])) or any(f.get("changed") for f in ((plv or {}).get("files") or []))
    if rewrote:
        # Studio Pro draws waveforms from the song's Cache folder: clear it so the rewritten files show as they are
        import shutil
        nf = os.path.normpath(folder)
        sf = os.path.dirname(os.path.abspath(song)) if song else (
            os.path.dirname(os.path.abspath(nf)) if os.path.basename(nf).lower() == "media" else None)
        cdir = os.path.join(sf, "Cache") if sf else None
        if cdir and os.path.isdir(cdir):
            try:
                shutil.rmtree(cdir)
                cache_cleared = cdir
            except OSError as e:
                cache_cleared = f"couldn't clear {cdir} ({e}) - close the song and delete that Cache folder"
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
    plan["cache_cleared"] = cache_cleared
    plan["not_on_timeline"] = not_used
    import datetime
    from . import __version__
    nf_ = os.path.normpath(os.path.abspath(folder))
    plan["song_file"] = os.path.abspath(song) if song else None
    plan["song_name"] = (os.path.splitext(os.path.basename(song))[0] if song else
                         os.path.basename(os.path.dirname(nf_)) if os.path.basename(nf_).lower() == "media"
                         else os.path.basename(nf_))
    plan["folder"] = nf_
    plan["version"] = __version__
    plan["date"] = datetime.date.today().isoformat()
    if song:
        from .songwriter import apply_to_song
        if progress:
            progress("Writing the Studio Pro song", 0.97)
        plan["song_result"] = apply_to_song(song, plan)
    out, report = write_all(plan, folder, progress)
    if progress:
        progress(f"Done: {len(files)} tracks. Script written to {out}", 1.0)
    return out, report, plan
