"""Write the mix script: HTML report, plain-text script, JSON, Fat Channel presets."""
import datetime
import html
import json
import os
import re

from .fatchannel import write_preset
from .compressor import write_preset as write_comp_preset
from .proeq import write_preset as write_eq_preset

PALETTE = ["#4C78A8", "#F58518", "#54A24B", "#B279A2", "#E45756", "#72B7B2", "#EECA3B", "#9D755D"]


def safe_name(name):
    s = re.sub(r"[^\w .\-]+", " ", name, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip() or "Track"


def write_all(plan, folder, progress=None):
    base = os.path.dirname(os.path.abspath(folder)) if os.path.basename(os.path.normpath(folder)).lower() == "media" else folder
    out = os.path.join(base, "Mix Prep")   # never inside Studio Pro's Media folder
    pres = os.path.join(out, "Fat Channel Presets")
    cpres = os.path.join(out, "Compressor Presets")
    os.makedirs(pres, exist_ok=True)
    os.makedirs(cpres, exist_ok=True)
    epres = os.path.join(out, "Pro EQ Presets")
    os.makedirs(epres, exist_ok=True)
    for r in plan["tracks"]:
        title = f"MP {safe_name(r['name'])}"
        path = os.path.join(pres, title + ".preset")
        f = r["fat"]
        write_preset(path, title, dict(hpf=f.get("hpf"), gate=f.get("gate"), comp=f.get("comp"),
                                       eq=[dict(b) for b in f.get("eq", [])]),
                     description=f"Mix Prep starting point for {r['name']} ({r['role_label']})")
        r["fat_preset"] = os.path.relpath(path, out)
        r["comp_presets"] = []
        if r.get("comp2"):
            t2 = f"MP {safe_name(r['name'])} - Comp 2"
            write_comp_preset(os.path.join(cpres, t2 + ".preset"), t2, r["comp2"],
                              description=f"Mix Prep Comp 2 for {r['name']} (insert after Fat Channel)")
            r["comp_presets"].append(dict(kind="Comp 2", plugin="Compressor", preset=t2, sidechain=None))
        for e in r.get("proeq", []):
            te = f"MP {safe_name(r['name'])} - EQ {safe_name(e['kind'])}"
            write_eq_preset(os.path.join(epres, te + ".preset"), te, dict(bands=e["bands"]),
                            description=f"Mix Prep Pro EQ ({e['kind']}) for {r['name']}"
                                        + (f": set Sidechain to {e['sidechain']}" if e["sidechain"] else ""))
            e["preset"] = te
            r["comp_presets"].append(dict(kind="EQ " + e["kind"], plugin="Pro EQ", preset=te, sidechain=e["sidechain"]))
        for d in r["ducking"]:
            if d.get("comp"):
                t3 = f"MP {safe_name(r['name'])} - Duck from {safe_name(d['source'])}"
                write_comp_preset(os.path.join(cpres, t3 + ".preset"), t3, d["comp"],
                                  description=f"Mix Prep ducking for {r['name']}: set Sidechain to {d['source']}")
                d["preset"] = t3
                r["comp_presets"].append(dict(kind="Duck", plugin="Compressor", preset=t3, sidechain=d["source"]))
    mb = plan.get("mix_balance") or {}
    if mb.get("main_eq") is not None:
        write_eq_preset(os.path.join(epres, "MP Main Tone.preset"), "MP Main Tone",
                        dict(bands=mb["main_eq"], lowcut=40.0),
                        description="Mix Prep: gentle whole-mix tone for the Pro EQ on Main (after the glue Compressor)")
    with open(os.path.join(out, "mixscript.json"), "w", encoding="utf-8") as fh:
        json.dump(_json_plan(plan), fh, indent=2)
    with open(os.path.join(out, "Mix Script.txt"), "w", encoding="utf-8") as fh:
        fh.write(_text(plan))
    report = os.path.join(out, "Mix Script.html")
    with open(report, "w", encoding="utf-8") as fh:
        fh.write(_html(plan))
    return out, report


def _json_plan(plan):
    p = dict(plan)
    p["generator"] = "Mix Prep 0.1"
    p["created"] = datetime.datetime.now().isoformat(timespec="seconds")
    p["tracks"] = [{k: v for k, v in r.items() if k not in ("file",)} for r in plan["tracks"]]
    return p


def _text(plan):
    st = plan["settings"]
    L = []
    L.append("MIX PREP - REFERENCE MIX SCRIPT" + (f" - {plan['song_name']}" if plan.get("song_name") else ""))
    L.append("=" * 60)
    if plan.get("song_file"):
        L.append(f"Song: {plan['song_file']}")
    L.append(f"Stems: {plan.get('folder', '')}  |  Mix Prep {plan.get('version', '')}, {plan.get('date', '')}")
    L.append(f"Style {st['style']}{(' + learned ' + st['custom_name']) if st.get('custom_name') else ''} | Dynamics {st['dynamics']} | Feel {st['feel']} | Vocal {st['vocal']} | "
             f"Panning {st['panning']} | Space {st['space']} | Delay {st['delay']}")
    L.append(f"Tempo: {plan['bpm'] or 'unknown'} BPM ({plan['bpm_source']})")
    for sk in plan.get("skipped", []):
        L.append(f"SKIPPED: {sk['file']} - {sk['reason']}")
    mb = plan.get("mix_balance")
    if mb:
        L.append("")
        L.append(f"MIX BALANCE (target: {mb['style']})")
        L.append("  Octave   " + " ".join(f"{o if o < 1000 else str(o // 1000) + 'k':>6}" for o in mb["octaves"]))
        L.append("  Predicted" + " ".join(f"{v:+6.1f}" for v in mb["predicted"]))
        L.append("  Target   " + " ".join(f"{v:+6.1f}" for v in mb["target"]))
        if mb.get("tracks_only") and mb.get("main_eq"):
            L.append("  Tracks   " + " ".join(f"{v:+6.1f}" for v in mb["tracks_only"]) + "   (before the Main EQ)")
        for a in mb["actions"] or ["No build-ups found"]:
            L.append(f"  {a}")
    if plan.get("fader_shift"):
        L.append(f"  All faders shifted {plan['fader_shift']:+.1f} dB together (keeps the balance; turn up the bus/master)")
    tf = plan.get("time_fit")
    if tf:
        L.append("")
        L.append("FIT IN TIME (how the parts add up moment by moment)")
        for a in tf["actions"] or ["Everything fits around the core - no changes needed"]:
            L.append(f"  {a}")
        if tf["moments"]:
            L.append("  Moments to check (sudden jumps at starts/stops/entries):")
            for m in tf["moments"]:
                L.append(f"    {m['time']}  +{m['jump_db']} dB  ({m['tracks']})")
    au = plan.get("automation") or {}
    if au.get("lanes") or au.get("thin"):
        L.append("")
        L.append(f"VOLUME AUTOMATION ({au.get('mode')}; offsets from each fader, written to the Volume lanes)")
        for a in au["actions"]:
            L.append(f"  {a}")
        for name, ln in au["lanes"].items():
            moves = [p for p in ln["points"] if abs(p[1]) >= 0.5]
            lo = min(p[1] for p in ln["points"]); hi = max(p[1] for p in ln["points"])
            L.append(f"  {name}: {len(ln['points'])} points, {lo:+.1f} to {hi:+.1f} dB")
        for t in au["thin"]:
            L.append(f"  Idea - section {t['section']} at {t['at']} has {t['parts']} parts; to thin it for effect try "
                     "dropping or muting: " + ", ".join(t["candidates"]))
    sa = plan.get("send_automation") or {}
    if sa.get("lanes"):
        L.append("")
        L.append(f"SEND AUTOMATION ({sa.get('mode')}; offsets from each send level)")
        for a in sa["actions"]:
            L.append(f"  {a}")
        for name, by_fx in sa["lanes"].items():
            for fx, ln in by_fx.items():
                L.append(f"  {name} -> {fx}: {len(ln['points'])} points")
    nz = plan.get("normalize")
    if nz and nz.get("files"):
        L.append("")
        L.append(f"NORMALIZED TRACKS ({nz['mode']}; originals kept in Mix Prep/Originals)")
        for f in nz["files"]:
            L.append(f"  {f['file']}: {f.get('gain_db', 0):+.1f} dB" + (f"  ({f['note']})" if f.get("note") else ""))
    if plan.get("not_on_timeline"):
        L.append(f"  Not used in the song (ignored - not normalized, leveled or analyzed): "
                 f"{', '.join(plan['not_on_timeline'])}")
    if plan.get("cache_cleared"):
        L.append(f"  Waveform cache: {plan['cache_cleared']} cleared - Studio Pro redraws the waveforms when the song opens"
                 if not str(plan["cache_cleared"]).startswith("couldn't") else f"  Waveform cache: {plan['cache_cleared']}")
    pl_ = plan.get("phrase_level")
    if pl_ and pl_.get("files"):
        from .phraselevel import text_lines as _pl_lines
        L.append("")
        L += _pl_lines(pl_["files"], pl_["strength"], pl_["tracks"])
    prot = [r["name"] for r in plan["tracks"] if r.get("protected")]
    if prot:
        L.append("")
        L.append("PRIMARY - the must-hear parts (never cut, turned down or tucked by the automatic rules): " + ", ".join(prot))
    from .vocalspace import text_lines as _vs_lines
    from .balancecheck import text_lines as _bc_lines
    from .learnstyle import text_lines as _ls_lines
    _lr = plan.get("learned")
    L += _ls_lines(_lr, (_lr or {}).get("nudges"))
    L += _vs_lines(plan.get("vocal_space"))
    L += _bc_lines(plan.get("balance"))
    from .balancecheck import translation_text as _tr_lines
    L += _tr_lines(plan.get("translation"))
    from .balancecheck import mono_first_text as _mf_lines
    L += _mf_lines(plan.get("mono_first"))
    from .unmask import text_lines as _lo_lines
    L += _lo_lines(plan.get("leftover"))
    mo = plan.get("mono")
    if mo:
        L.append("")
        L.append(f"MONO CHECK: {mo['summary']}")
        for i in mo["issues"]:
            L.append(f"  {i}")
    ms = plan.get("master")
    if ms:
        L.append("")
        L.append("MASTER BUS (Main)")
        L.append(f"  {ms['text']}")
        L.append(f"  {ms['limiter']}")
        if ms.get("multiband"):
            from .multiband import text as _mbt
            L.append(f"  {_mbt(ms['multiband'])}")
    sr = plan.get("song_result")
    if sr:
        L.append("")
        L.append(f"STUDIO PRO SONG WRITTEN: {sr['song']}")
        L.append(f"  Channels set: {len(sr['matched'])}")
        for k, lbl in (("fx", "FX"), ("sidechains", "Sidechain"), ("missing", "Note"), ("unmatched_channels", "Channel with no stem"),
                       ("unmatched_tracks", "Stem with no channel")):
            for v in sr[k]:
                L.append(f"  {lbl}: {v}")
    if plan.get("pairs"):
        L.append("")
        L.append("MIC PAIRS (one instrument each)")
        for pr in plan["pairs"]:
            L.append(f"  {pr['primary']} + {pr['secondary']}: {pr.get('advice', '')} "
                     f"(correlation {pr['corr_zero']:+.2f} -> {pr['corr_best']:+.2f})")
    L.append("")
    L.append("FX CHANNELS")
    for fx in plan["fx_channels"]:
        L.append(f"  {fx['name']} ({fx['use']}): {fx['plugin']} - {fx['settings']}")
    L.append("")
    for r in plan["tracks"]:
        L.append("-" * 60)
        L.append(f"{r['name']}  [{r['role_label']}]  bus: {r['bus']}  pan: {r['pan_text']}  fader: {r['fader_db']:+.1f} dB"
                 + (f"  ({r['priority'].lower()})" if r.get("priority", "Normal") != "Normal" else ""))
        L.append(f"  Inserts: " + " -> ".join([f"Fat Channel [{os.path.basename(r.get('fat_preset', ''))}]"]
                 + [f"{c['plugin']} [{c['preset']}]" + (f" sidechain: {c['sidechain']}" if c['sidechain'] else "")
                    for c in r.get("comp_presets", [])]))
        for s in r["stages"]:
            L.append(f"  {s['stage']:<34} {s['setting']}")
            if s.get("why"):
                L.append(f"  {'':<34} ({s['why']})")
        for d in r["ducking"]:
            L.append(f"  DUCK from {d['source']}: {d['plugin']} - {d['setting']} ({d['why']})")
        for n in r["notes"]:
            L.append(f"  NOTE: {n}")
    L.append("")
    L.append("CONFLICTS")
    for c in plan["conflicts"]:
        L.append(f"  {c['a']} x {c['b']} @ {c['center']:.0f} Hz (score {c['score']:.2f}): {c['action']}")
    return "\n".join(L) + "\n"


def _e(s):
    return html.escape(str(s))


def _timeline_svg(plan):
    tracks = plan["tracks"]
    act = plan["activity"]
    if not act or not act[0]:
        return ""
    nb = len(act[0])
    bs = plan["block_s"]
    W, rowh, lab = 900, 16, 170
    H = 30 + rowh * len(tracks) + 10
    cw = (W - lab) / nb
    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Track activity and sections">']
    label_col = {}
    for s in plan["sections"]:
        x0 = lab + s["start"] / bs * cw
        x1 = lab + s["end"] / bs * cw
        col = label_col.setdefault(s["label"], PALETTE[len(label_col) % len(PALETTE)])
        parts.append(f'<rect x="{x0:.1f}" y="2" width="{max(x1 - x0 - 1, 1):.1f}" height="18" rx="3" fill="{col}" opacity="0.85"/>')
        parts.append(f'<text x="{x0 + 4:.1f}" y="15" font-size="11" fill="#fff">{_e(s["label"])}'
                     f'{" ★" if s.get("hint") else ""}</text>')
    for i, r in enumerate(tracks):
        y = 26 + i * rowh
        parts.append(f'<text x="{lab - 6}" y="{y + 11}" font-size="11" text-anchor="end" fill="currentColor">{_e(r["name"][:26])}</text>')
        for b in range(nb):
            if act[i][b]:
                parts.append(f'<rect x="{lab + b * cw:.1f}" y="{y + 2}" width="{max(cw - 0.5, 0.5):.1f}" height="{rowh - 5}" fill="#4C78A8" opacity="0.8"/>')
    parts.append("</svg>")
    return "".join(parts)


def _balance_html(plan):
    mb = plan.get("mix_balance")
    if not mb:
        return ""
    lab = [str(o) if o < 1000 else f"{o // 1000}k" for o in mb["octaves"]]
    W, H, pad = 640, 200, 36
    extra = mb.get("tracks_only") if mb.get("main_eq") else None
    lo = min(mb["predicted"] + mb["target"] + (extra or [])) - 2
    hi = max(mb["predicted"] + mb["target"] + (extra or [])) + 2
    def xy(i, v):
        return pad + i * (W - 2 * pad) / (len(lab) - 1), 10 + (hi - v) / (hi - lo) * (H - 40)
    def line(vals, col, dash=""):
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in (xy(i, v) for i, v in enumerate(vals)))
        return f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2.5" {dash}/>'
    ticks = "".join(f'<text x="{xy(i, lo)[0]:.1f}" y="{H - 8}" font-size="11" text-anchor="middle" fill="currentColor">{l}</text>'
                    for i, l in enumerate(lab))
    svg = (f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px">{ticks}'
           + line(mb["target"], "#999", 'stroke-dasharray="5 4"')
           + (line(extra, "#c08a3e", 'stroke-dasharray="2 3" stroke-opacity="0.8"') if extra else "")
           + line(mb["predicted"], "#2f6f9f") + "</svg>")
    acts = "".join(f"<li>{_e(a)}</li>" for a in mb["actions"]) or "<li>No build-ups found</li>"
    shift = (f"<p class=meta>All faders were shifted {plan['fader_shift']:+.1f} dB together so none goes above +6 "
             "(the balance is unchanged; bring the level up on the bus or master).</p>") if plan.get("fader_shift") else ""
    return (f"<h2>Mix balance</h2><p class=meta>Predicted tonal balance of the whole mix (blue) against the "
            f"<b>{_e(mb['style'])}</b> target (dashed), octave bands relative to 1 kHz, after Mix Prep's moves"
            + (", with the gentle Main bus Pro EQ (orange dotted = the tracks alone, before the Main EQ)" if extra else "")
            + ".</p>"
            f"{svg}<ul>{acts}</ul>{shift}")


def _timefit_html(plan):
    tf = plan.get("time_fit")
    if not tf:
        return ""
    acts = "".join(f"<li>{_e(a)}</li>" for a in tf["actions"]) or "<li>Everything fits around the core - no changes needed</li>"
    mom = "".join(f"<tr><td>{_e(m['time'])}</td><td class=n>+{m['jump_db']} dB</td><td>{_e(m['tracks'])}</td></tr>"
                  for m in tf["moments"])
    st = tf.get("stats", {})
    facts = []
    if st.get("max_bgv_at_once"):
        facts.append(f"Up to {st['max_bgv_at_once']} backing vocals sing at once (at {st.get('max_bgv_time', '?')})")
    if "lead_clear_db" in st:
        facts.append(f"Lead vocal's 1-4 kHz stays about {st['lead_clear_db']:.0f} dB clear of the supporting parts")
    if "core_clear_db" in st:
        facts.append(f"Core parts stay about {st['core_clear_db']:.0f} dB above the supporting parts")
    return ("<h2>Fit in time</h2><p class=meta>The core (lead vocal and everything placed Front) is the bed; every other "
            "part has to fit around it in every moment, not just on average.</p>"
            + (f"<p>{_e('. '.join(facts))}.</p>" if facts else "")
            + f"<ul>{acts}</ul>"
            + (f"<h4>Moments to check</h4><p class=meta>Sudden jumps in the whole mix - a start after a stop, a stack "
               f"entering, a big hit. Listen to these spots.</p><table><tr><th>Time</th><th class=n>Jump</th>"
               f"<th>Biggest contributors</th></tr>{mom}</table>" if mom else ""))


def _automation_html(plan):
    au = plan.get("automation") or {}
    if not (au.get("lanes") or au.get("thin")):
        return ""
    rows = ""
    for name, ln in au["lanes"].items():
        pts = ln["points"]
        lo, hi = min(p[1] for p in pts), max(p[1] for p in pts)
        moves = []
        for a, b in zip(pts, pts[1:]):
            if b[1] != a[1]:
                moves.append(f"{int(b[0] // 60)}:{int(b[0] % 60):02d} {b[1]:+.1f}")
        rows += (f"<tr><td>{_e(name)}</td><td class=n>{lo:+.1f} / {hi:+.1f}</td>"
                 f"<td class=why>{_e(', '.join(moves[:14]) + (' ...' if len(moves) > 14 else ''))}</td></tr>")
    thin = "".join(f"<li>Section <b>{_e(t['section'])}</b> at {_e(t['at'])} has {t['parts']} parts playing. "
                   f"To thin it out for effect, try dropping or muting: {_e(', '.join(t['candidates']))}</li>"
                   for t in au["thin"])
    acts = "".join(f"<li>{_e(a)}</li>" for a in au["actions"])
    return (f"<h2>Volume automation</h2><p class=meta>{_e(au.get('mode', ''))}: written to each track's Volume lane "
            "as offsets from its fader (lane = fader + offset), changing per phrase with short ramps. "
            "Edit or delete any of it in Studio Pro.</p>"
            + (f"<ul>{acts}</ul>" if acts else "")
            + (f"<table><tr><th>Track</th><th class=n>Range (dB)</th><th>Changes (time, offset)</th></tr>{rows}</table>"
               if rows else "")
            + (f"<h4>Ideas to thin the mix</h4><p class=meta>Suggestions only - nothing is muted for you.</p><ul>{thin}</ul>"
               if thin else ""))


def _sendauto_html(plan):
    sa = plan.get("send_automation") or {}
    if not sa.get("lanes"):
        return ""
    rows = ""
    for name, by_fx in sa["lanes"].items():
        for fx, ln in by_fx.items():
            pts = ln["points"]
            moves = [f"{int(b[0] // 60)}:{int(b[0] % 60):02d} {b[1]:+.1f}" for a, b in zip(pts, pts[1:]) if b[1] != a[1]]
            rows += (f"<tr><td>{_e(name)}</td><td>{_e(fx)} ({ln['send_db']:+.0f} dB)</td>"
                     f"<td class=why>{_e(', '.join(moves[:14]) + (' ...' if len(moves) > 14 else ''))}</td></tr>")
    acts = "".join(f"<li>{_e(a)}</li>" for a in sa["actions"])
    note = sa.get("written_note") or ("Written to each send's automation lane as offsets from the send level "
                                      "(lane = send + offset).")
    return (f"<h2>Send automation</h2><p class=meta>{_e(sa.get('mode', ''))}: {_e(note)} Edit or delete any of it "
            "in Studio Pro.</p>" + (f"<ul>{acts}</ul>" if acts else "")
            + f"<table><tr><th>Track</th><th>Send</th><th>Changes (time, offset)</th></tr>{rows}</table>")


def _ignored_html(plan):
    ig = plan.get("not_on_timeline")
    if not ig:
        return ""
    return (f"<p class=meta><b>Not used in the song:</b> {_e(', '.join(ig))} - in the Media folder but no clip on "
            "the timeline uses them, so they were ignored (not normalized, leveled or analyzed).</p>")


def _normalize_html(plan):
    nz = plan.get("normalize")
    if not nz or not nz.get("files"):
        return ""
    ch = [f for f in nz["files"] if f.get("changed")]
    rows = "".join(f"<tr><td>{_e(f['file'])}</td><td class=n>{f.get('gain_db', 0):+.1f}</td>"
                   f"<td class=n>{f.get('peak_before', '')}</td><td class=n>{f.get('rms_before', '')}</td>"
                   f"<td class=why>{_e(f.get('note', ''))}</td></tr>" for f in nz["files"])
    cc = plan.get("cache_cleared")
    cc_txt = "" if not cc else (f" Studio Pro's waveform cache (<code>{_e(cc)}</code>) was cleared, so the song shows "
                                "the new waveforms when it opens." if not str(cc).startswith("couldn't") else f" {_e(cc)}.")
    return (f"<h2>Normalized tracks</h2><p class=meta>{_e(nz['mode'])}: {len(ch)} of {len(nz['files'])} files rewritten "
            "in place (same bit depth, sample rate and metadata). The originals are in "
            "<code>Mix Prep/Originals</code> - 'Restore originals' puts them back. Files already at level were left "
            "alone, so running it again changes nothing. Your original song now plays these levels too." + cc_txt + "</p>"
            "<table><tr><th>File</th><th class=n>Gain (dB)</th><th class=n>Peak before</th>"
            f"<th class=n>RMS before (playing)</th><th>Note</th></tr>{rows}</table>")


def _phrase_html(plan):
    pl_ = plan.get("phrase_level")
    if not pl_ or not pl_.get("files"):
        return ""
    rows = "".join(
        f"<tr><td>{_e(f['file'])}</td><td class=n>{f.get('leveled', 0)} of {f.get('phrases', 0)}</td>"
        f"<td class=n>{(str(f.get('max_down', 0)) + ' to +' + str(f.get('max_up', 0))) if f.get('changed') else '-'}</td>"
        f"<td class=n>{f.get('held_change', '-')}</td><td class=n>{f.get('held_big', '-')}</td>"
        f"<td class=why>{_e(f.get('note', ''))}</td></tr>" for f in pl_["files"])
    return (f"<h2>Phrase leveling</h2><p class=meta>{_e(pl_['strength'])}, {_e(pl_['tracks'])}: inside steady "
            "passages, a phrase that sticks out moved part of the way toward its neighbours (Gentle half, up to 3 dB; "
            "Medium three quarters, up to 4.5 dB), ramping in the gaps. Where the level is moving - a build, a drop, "
            "a quiet verse into a loud chorus - and for lines more than 7 dB off (a shout, a whisper) nothing was "
            "touched. Rewritten in place; originals in <code>Mix Prep/Originals</code>.</p>"
            "<table><tr><th>File</th><th class=n>Phrases leveled</th><th class=n>Range (dB)</th>"
            "<th class=n>Left: level moving</th><th class=n>Left: deliberate</th><th>Note</th></tr>"
            f"{rows}</table>")


def _mono_master_html(plan):
    from .vocalspace import html as _vs_html
    from .balancecheck import html as _bc_html
    from .balancecheck import mono_first_html as _mf_html
    from .unmask import html as _lo_html
    from .balancecheck import translation_html as _tr_html
    from .learnstyle import html as _ls_html
    _lr = plan.get("learned")
    out = _ls_html(_lr, (_lr or {}).get("nudges"), _e) + _lo_html(plan.get("leftover"), _e) + _mf_html(plan.get("mono_first"), _e) + _vs_html(plan.get("vocal_space"), _e) + _bc_html(plan.get("balance"), _e) + _tr_html(plan.get("translation"), _e)
    mo = plan.get("mono")
    if mo:
        items = "".join(f"<li>{_e(i)}</li>" for i in mo["issues"])
        out += (f"<h2>Mono check</h2><p><b>{_e(mo['summary'])}</b></p>"
                "<p class=meta>Predicted level change of each part when the mix is folded to mono (phones, "
                "club and store speakers, some car systems). Centered parts don't change; hard-panned parts drop "
                "about 3 dB; stereo tracks with out-of-phase content can drop much more.</p>"
                + (f"<ul>{items}</ul>" if items else ""))
    ms = plan.get("master")
    if ms:
        from .multiband import text as _mbt
        _mb = f"<li>{_e(_mbt(ms['multiband']))}</li>" if ms.get("multiband") else ""
        out += (f"<h2>Master bus (Main)</h2><ul><li>{_e(ms['text'])}</li>{_mb}<li>{_e(ms['limiter'])}</li></ul>")
    return out


def _song_html(plan):
    sr = plan.get("song_result")
    if not sr:
        return ""
    items = [f"<li><b>FX:</b> {_e(v)}</li>" for v in sr.get("fx", [])]
    items += [f"<li><b>Sidechain:</b> {_e(v)}</li>" for v in sr["sidechains"]]
    items += [f"<li><b>Note:</b> {_e(v)}</li>" for v in sr["missing"]]
    items += [f"<li><b>Channel with no stem:</b> {_e(v)}</li>" for v in sr["unmatched_channels"]]
    items += [f"<li><b>Stem with no channel:</b> {_e(v)}</li>" for v in sr["unmatched_tracks"]]
    return (f"<h2>Studio Pro song</h2><p>Written: <code>{_e(sr['song'])}</code> — {len(sr['matched'])} channels set "
            "(inserts, fader, pan, polarity, sidechains, FX sends). Your original song is unchanged. Unused Compressor and "
            "Pro EQ slots were set to neutral (1:1 / flat).</p>" + (f"<ul>{''.join(items)}</ul>" if items else ""))


def _pairs_html(plan):
    if not plan.get("pairs"):
        return ""
    rows = "".join(
        f"<tr><td>{_e(p['primary'])} + {_e(p['secondary'])}</td><td class=n>{p['corr_zero']:+.2f}</td>"
        f"<td class=n>{p['corr_best']:+.2f}</td><td class=n>{p['lag_ms']:+.2f} ms</td>"
        f"<td>{'inverted' if p['polarity'] < 0 else 'normal'}</td><td>{_e(p.get('advice', ''))}</td></tr>"
        for p in plan["pairs"])
    return ("<h2>Mic pairs</h2><p class=meta>Two mics on one source, treated as one instrument. Correlation near +1 "
            "means they add up fully; near 0 or negative means the low end cancels.</p>"
            "<table><tr><th>Pair</th><th class=n>As recorded</th><th class=n>Best</th><th class=n>Offset</th>"
            f"<th>Polarity</th><th>Fix</th></tr>{rows}</table>")


def _html(plan):
    st = plan["settings"]
    rows = []
    for i, r in enumerate(plan["tracks"]):
        sends = ", ".join(f"{x['fx'].split(' (')[0]} {x['level_db']}" for x in r["sends"])
        rows.append(f"<tr><td><a href='#t{i}'>{_e(r['name'])}</a></td><td>{_e(r['role_label'])}</td>"
                    f"<td>{_e(r['bus'])}{' <b>· primary</b>' if r.get('protected') else ''}</td>"
                    f"<td class=n>{r['measures']['lufs']:.1f}</td>"
                    f"<td class=n>{r['fader_db']:+.1f}</td><td class=n>{_e(r['pan_text'])}</td>"
                    f"<td>{_e(sends)}</td></tr>")
    cards = []
    for i, r in enumerate(plan["tracks"]):
        st_rows = "".join(
            f"<tr><th>{_e(s['stage'])}</th><td>{_e(s['plugin'])}</td><td>{_e(s['setting'])}"
            f"{'<div class=why>' + _e(s['why']) + '</div>' if s.get('why') else ''}</td></tr>" for s in r["stages"])
        duck = "".join(f"<li><b>Duck from {_e(d['source'])}</b>: {_e(d['plugin'])}: {_e(d['setting'])} "
                       f"<span class=why>{_e(d['why'])}</span></li>" for d in r["ducking"])
        notes = "".join(f"<li>{_e(n)}</li>" for n in r["notes"])
        m = r["measures"]
        cards.append(f"""
<section class=card id="t{i}">
  <h3>{_e(r['name'])} <span class=tag>{_e(r['role_label'])}</span> <span class=tag>{_e(r['bus'])}</span>
      <span class=tag>{'stereo' if r['stereo'] else 'mono'}</span></h3>
  <p class=meta>{m['lufs']:.1f} LUFS · peak {m['peak_db']:.1f} dBFS · spread {m['spread']:.1f} dB ·
     transients {m['transient_db']:.0f} dB · plays {m['active_pct']:.0f}% of the song ·
     {('edited on the timeline: ' + str(r['timeline']['clips']) + ' clip' + ('s' if r['timeline']['clips'] != 1 else '') + (', fades' if r['timeline']['fades'] else '') + ' ·') if r.get('timeline') else ''}
     </p>
  <p class=inserts><b>Inserts:</b> {' → '.join(['Fat Channel <code>' + _e(os.path.basename(r.get('fat_preset', ''))) + '</code>']
     + [_e(c['plugin']) + ' <code>' + _e(c['preset']) + '</code>' + (' <b>· Sidechain: ' + _e(c['sidechain']) + '</b>' if c['sidechain'] else '')
        for c in r.get('comp_presets', [])])}</p>
  <table class=chain>{st_rows}</table>
  {'<h4>Sidechain ducking</h4><ul>' + duck + '</ul>' if duck else ''}
  {'<h4>Notes</h4><ul>' + notes + '</ul>' if notes else ''}
</section>""")
    conf = "".join(
        f"<tr><td>{_e(c['a'])}</td><td>{_e(c['b'])}</td><td class=n>{c['center']:.0f} Hz</td>"
        f"<td class=n>{c['score'] * 100:.0f}%</td><td>{_e(', '.join(c.get('sections', [])) or 'all')}</td>"
        f"<td>{_e(c['action'])}</td></tr>" for c in plan["conflicts"])
    fx = "".join(f"<tr><th>{_e(f['name'])} <span class=why>({_e(f['use'])})</span></th><td>{_e(f['plugin'])}</td><td>{_e(f['settings'])}</td></tr>"
                 for f in plan["fx_channels"])
    secs = " → ".join(f"{s['label']} ({int(s['start'] // 60)}:{int(s['start'] % 60):02d})" for s in plan["sections"])
    return f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8>
<title>Mix Script{(' - ' + _e(plan['song_name'])) if plan.get('song_name') else ''}</title><meta name=viewport content="width=device-width,initial-scale=1">
<style>
:root{{color-scheme:light dark;--bg:#fbfaf7;--fg:#1d1d1f;--mut:#6b6b70;--line:#e3e1dc;--card:#fff;--acc:#2f6f9f}}
@media (prefers-color-scheme:dark){{:root{{--bg:#17181a;--fg:#ececec;--mut:#9a9aa0;--line:#2c2e31;--card:#1f2124;--acc:#7fb3dd}}}}
body{{font:15px/1.5 system-ui,Segoe UI,sans-serif;background:var(--bg);color:var(--fg);margin:0;padding:32px;max-width:1100px;margin:auto}}
h1{{font-size:26px;margin:0 0 4px}} h2{{font-size:18px;margin:32px 0 10px;border-bottom:1px solid var(--line);padding-bottom:4px}}
h3{{margin:0 0 4px;font-size:16px}} h4{{margin:12px 0 4px;font-size:13px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}}
.meta,.why{{color:var(--mut);font-size:13px}} .tag{{font-size:11px;font-weight:500;border:1px solid var(--line);border-radius:10px;padding:1px 7px;margin-left:4px;color:var(--mut)}}
table{{border-collapse:collapse;width:100%;font-size:14px}} td,th{{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{font-weight:600;white-space:nowrap}} .n{{text-align:right;font-variant-numeric:tabular-nums}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:14px 0}}
.chain th{{width:210px;color:var(--acc)}} .chain td:nth-child(2){{width:190px;color:var(--mut)}}
a{{color:var(--acc)}} code{{font-size:12px}} .inserts{{font-size:13px;margin:4px 0 10px}} .settings span{{display:inline-block;margin-right:16px}}
</style></head><body>
<h1>Mix Script{(' - ' + _e(plan['song_name'])) if plan.get('song_name') else ''}</h1>
<p class=meta>{('Song <code>' + _e(plan['song_file']) + '</code> &middot; ') if plan.get('song_file') else ''}Stems <code>{_e(plan.get('folder', ''))}</code> &middot; Mix Prep {_e(plan.get('version', ''))}, {_e(plan.get('date', ''))}</p>
<p class="meta settings"><span>Style <b>{_e(st['style'])}{(' + learned ' + _e(st['custom_name'])) if st.get('custom_name') else ''}</b></span><span>Dynamics <b>{_e(st['dynamics'])}</b></span>
<span>Feel <b>{_e(st['feel'])}</b></span><span>Vocal <b>{_e(st['vocal'])}</b></span><span>Panning <b>{_e(st['panning'])}</b></span>
<span>Space <b>{_e(st['space'])}</b></span><span>Delay <b>{_e(st['delay'])}</b></span>
<span>Mix style <b>{_e((plan.get('mix_balance') or {}).get('style', ''))}</b></span>
<span>Tempo <b>{_e(plan['bpm'] or '?')}</b> BPM ({_e(plan['bpm_source'])})</span></p>
<p class=meta>A starting point from the analysis, meant to be adjusted by ear. Chain order per track: HPF → Comp 1 → EQ → Comp 2 →
Transient/Sibilance/Harshness → Mod FX → Delay → Reverb → Pan. HPF, gate, Comp 1 and EQ are in each track's Fat Channel preset.</p>

{''.join('<p class=meta><b>Skipped:</b> ' + _e(sk['file']) + ' – ' + _e(sk['reason']) + '</p>' for sk in plan.get('skipped', []))}
<h2>Song map</h2>
<p class=meta>Sections where the arrangement changes: {_e(secs)} (★ = fullest section, likely chorus)</p>
{_timeline_svg(plan)}

<h2>Overview</h2>
<table><tr><th>Track</th><th>Role</th><th>Bus</th><th class=n>LUFS</th><th class=n>Fader</th><th class=n>Pan</th><th>Sends (dB)</th></tr>
{''.join(rows)}</table>

{_balance_html(plan)}
{_timefit_html(plan)}
{_automation_html(plan)}
{_sendauto_html(plan)}
{_ignored_html(plan)}{_normalize_html(plan)}{_phrase_html(plan)}
{_mono_master_html(plan)}
{_song_html(plan)}
{_pairs_html(plan)}
<h2>FX channels to create</h2>
<table class=chain>{fx}</table>

<h2>Conflicts between tracks</h2>
<p class=meta>Bands where two tracks are both strong at the same time. Score = share of their shared playing time that they clash.</p>
<table><tr><th>Track</th><th>With</th><th class=n>Center</th><th class=n>Score</th><th>Sections</th><th>Plan</th></tr>{conf or '<tr><td colspan=6>No significant conflicts found.</td></tr>'}</table>

<h2>Track by track</h2>
{''.join(cards)}
<p class=meta>Generated by Mix Prep {datetime.date.today().isoformat()}</p>
</body></html>"""
