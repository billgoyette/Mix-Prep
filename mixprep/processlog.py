"""What Mix Prep has already done to the files in a folder: Normalize and Phrase leveling.

Kept beside the originals, in <folder>/Mix Prep/Originals/processed.json: for each file and step, the setting,
the date, and a fingerprint of the file as Mix Prep left it. A file counts as already done only while it still
matches that fingerprint - a re-recorded or re-exported file is treated as new.
"""
import datetime
import hashlib
import json
import os

LOG = "processed.json"
STEP_NAMES = {"normalize": "normalized", "phrase_level": "phrase-leveled"}


def _path(folder):
    from .normalize import BACKUP_DIR
    return os.path.join(folder, BACKUP_DIR, LOG)


def fingerprint(path):
    h = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as fh:
        while True:
            b = fh.read(1 << 20)
            if not b:
                break
            h.update(b)
    return f"{os.path.getsize(path)}:{h.hexdigest()}"


def load(folder):
    try:
        with open(_path(folder), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save(folder, log):
    p = _path(folder)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(log, fh, indent=1)
    os.replace(tmp, p)


def record(folder, path, step, setting):
    """Note that this step has been done to this file (as it is now on disk)."""
    log = load(folder)
    ent = log.setdefault(os.path.basename(path), {})
    ent[step] = dict(setting=setting, date=datetime.date.today().isoformat(), fp=fingerprint(path))
    # a later step changes the file: earlier steps still count as done, so refresh their fingerprints too
    for k, v in ent.items():
        if k != step:
            v["fp"] = ent[step]["fp"]
    save(folder, log)


def done_before(folder, files, step):
    """[(file name, dict(setting, date))] for files that already had this step and haven't changed since."""
    log = load(folder)
    out = []
    for p in files:
        e = (log.get(os.path.basename(p)) or {}).get(step)
        if not e:
            continue
        try:
            if fingerprint(p) == e.get("fp"):
                out.append((os.path.basename(p), dict(setting=e.get("setting"), date=e.get("date"))))
        except OSError:
            pass
    return out


def forget(folder, names=None):
    """Drop the record (after Restore originals)."""
    if names is None:
        try:
            os.remove(_path(folder))
        except OSError:
            pass
        return
    log = load(folder)
    for n in names:
        log.pop(n, None)
    save(folder, log)


def on_timeline(files, song):
    """The files a song's timeline uses (all of them when there's no song, or none of them match - a separate
    stem export). Returns (used, ignored)."""
    if not song or not os.path.isfile(song):
        return list(files), []
    try:
        from .envelope import timeline_events
        tl = timeline_events(song)
    except Exception:
        return list(files), []
    if not tl:
        return list(files), []

    def hit(p):
        n = os.path.basename(p).lower()
        return n in tl or n.replace("_", " ") in tl
    if not any(hit(p) for p in files):
        return list(files), []
    return [p for p in files if hit(p)], [os.path.basename(p) for p in files if not hit(p)]
