"""Arrangement: how many things is the ear following at once, and what to pull back when it's too many.

Built on the standard producer's model (Bobby Owsinski, The Mixing Engineer's Handbook): a song is made of five
kinds of arrangement ELEMENT -
  Foundation  the rhythm section: drums and the bass when it locks with the kick
  Pad         sustained parts: pads, strings, organ, choir, held chords
  Rhythm      parts playing against the foundation: strummed or picked guitars, comping keys, percussion, loops
  Lead        the lead vocal (with any harmonies sung with it), or a solo when the vocal rests
  Fills       answers in the spaces between lead lines: guitar licks, harmonica, steel, echo vocals
Parts playing the same rhythm count as ONE element (a doubled guitar, a vocal with its harmonies, a choir stack).
The rule of thumb: about four elements at once is the limit - three often works best, five rarely does, and more
turns to mush. Fills belong in the gaps of the lead, not on top of it.

Classic moves this follows:
  - Over the limit, pull back the part that adds least: newest to enter, set back in the mix, quietest, or a second
    part of the same kind - never a Protected track, the lead or the foundation.
  - Builds add one element at a time; when several enter together over the limit, the later-priority ones wait.
  - Fills play in the lead's gaps; a fill playing over the singing is ducked while the lead sings.
  - Contrast between sections (verse sparser than chorus, the last chorus the biggest, intro sparse) is reported.
Output: suggestions for the report, and - for Gentle / Mute - volume-lane offsets (dB per frame) per track.
Deterministic: the same tracks and settings always give the same result.
"""
import numpy as np

THIN = ["Off", "Suggest", "Gentle", "Mute"]
DIP = {"Suggest": 0.0, "Gentle": -6.0, "Mute": -40.0}
FILL_DIP = {"Suggest": 0.0, "Gentle": -4.0, "Mute": -10.0}     # a fill under the singing: duck, don't remove
LIMIT = 4

FOUNDATION = ("kick", "snare", "toms", "hats", "overheads", "room", "drums")
PAD = ("pad", "strings", "organ", "choir")
RHYTHM = ("acoustic", "electric", "piano", "percussion", "shaker", "tambourine", "mandolin", "banjo")
FILLS = ("lead_guitar", "harmonica", "fiddle", "steel", "dobro")
JOB_ORDER = ["foundation", "lead", "rhythm", "pad", "fills"]
JOB_LABEL = dict(foundation="Foundation", pad="Pad", rhythm="Rhythm", lead="Lead", fills="Fills")


def _mmss(sec):
    return f"{int(sec // 60)}:{int(sec % 60):02d}"


def _onsets(t, n):
    """Onset strength per frame: how much the level jumps up (summed over bands, half-wave rectified)."""
    b = t.band_db[:, :n]
    d = np.diff(b, axis=1, prepend=b[:, :1])
    return np.clip(d, 0, None).sum(axis=0)


def _corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    den = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / den) if den > 0 else 0.0


def _job(t, lead_act, act, ons, kick_ons):
    """The element kind of one track (its role first, then how it actually plays)."""
    r = t.role
    v = getattr(t, "variant", r)
    if r == "lead_vocal":
        return "lead"
    if r in FOUNDATION:
        return "foundation"
    if r == "bass":
        return "foundation"                                     # bass and drums are the foundation together
    if r in ("bgv", "choir"):
        if r == "choir" and v != "bgv":
            return "pad"
        sung = act.sum()
        with_lead = (act & lead_act).sum() / sung if sung else 0.0
        return "lead" if with_lead >= 0.5 else "fills"          # harmonies fuse with the lead; echoes answer it
    if r in PAD:
        return "pad"
    if r in FILLS or v in ("synth_lead", "sax", "brass", "woodwinds", "solo_strings"):
        return "fills"
    if r in ("electric",) and lead_act.any():
        sung = act.sum()
        in_gaps = (act & ~lead_act).sum() / sung if sung else 0.0
        if in_gaps >= 0.7 and act.mean() < 0.5:
            return "fills"                                      # plays mostly between the vocal lines
    if r in RHYTHM:
        return "rhythm"
    if v in ("fx",):
        return "fx"
    return "rhythm"


def plan_arrangement(tracks, recs, st, sections, depth, bpm):
    mode = st.get("thin", "Suggest")
    if mode not in DIP or not tracks:
        return dict(mode="Off", elements=[], sections=[], moves=[], notes=[], offsets={})
    n = min(t.band_db.shape[1] for t in tracks)
    dt = tracks[0].frame_dt
    bar = 4 * 60.0 / bpm if bpm else 2.0
    nb = max(int(np.ceil(n * dt / bar)), 1)
    act = [t.frame_active[:n].astype(bool) for t in tracks]
    ons = [_onsets(t, n) for t in tracks]
    lead_idx = [i for i, t in enumerate(tracks) if t.role == "lead_vocal"]
    lead_act = np.zeros(n, bool)
    for i in lead_idx:
        lead_act |= act[i]
    kicks = [i for i, t in enumerate(tracks) if t.role in ("kick", "drums")]
    kick_ons = ons[kicks[0]] if kicks else None
    jobs = [_job(t, lead_act, act[i], ons[i], kick_ons) for i, t in enumerate(tracks)]

    # elements: same job + playing the same rhythm (onsets move together) = one element
    parent = list(range(len(tracks)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for j in ("foundation", "lead", "pad"):                        # these fuse as one element each
        idx = [i for i, x in enumerate(jobs) if x == j]
        for i in idx[1:]:
            parent[find(i)] = find(idx[0])
    for j in ("rhythm", "fills"):
        idx = [i for i, x in enumerate(jobs) if x == j]
        for a_ in range(len(idx)):
            for b_ in range(a_ + 1, len(idx)):
                i, k = idx[a_], idx[b_]
                both = act[i] & act[k]
                if both.sum() < 0.5 * min(act[i].sum(), act[k].sum()):
                    continue
                if _corr(ons[i][both], ons[k][both]) >= 0.5:
                    parent[find(k)] = find(i)
    groups = {}
    for i in range(len(tracks)):
        if jobs[i] != "fx":
            groups.setdefault(find(i), []).append(i)
    elements = []
    for root_, mem in sorted(groups.items(), key=lambda kv: (JOB_ORDER.index(jobs[kv[0]]), tracks[kv[1][0]].name)):
        job = jobs[mem[0]]
        names = [tracks[i].name for i in mem]
        same = sum(1 for e in elements if e["job"] == job)
        label = JOB_LABEL[job] + (f" {same + 1}" if job in ("rhythm", "fills") else "")
        elements.append(dict(job=job, label=label, tracks=names, idx=mem,
                             protected=any(recs[i].get("protected") for i in mem),
                             depth=max(depth(tracks[i]) for i in mem)))
    for e in elements:                                              # number only kinds with several elements
        if e["job"] in ("rhythm", "fills") and sum(1 for x in elements if x["job"] == e["job"]) == 1:
            e["label"] = JOB_LABEL[e["job"]]

    # which elements play in each bar
    gain = [10 ** (r["fader_db"] / 10) for r in recs]
    pw = [(10 ** (t.band_db[:, :n] / 10)).sum(axis=0) * g for t, g in zip(tracks, gain)]
    on = np.zeros((len(elements), nb), bool)
    lvl = np.full((len(elements), nb), -120.0)
    for e_i, e in enumerate(elements):
        for b in range(nb):
            a, z = int(b * bar / dt), min(int((b + 1) * bar / dt), n)
            if z <= a:
                continue
            frac = max(float(act[i][a:z].mean()) for i in e["idx"])
            on[e_i, b] = frac >= 0.35
            p = sum(float(pw[i][a:z].mean()) for i in e["idx"])
            lvl[e_i, b] = 10 * np.log10(p + 1e-20)
    first_bar = [int(np.argmax(on[e_i])) if on[e_i].any() else nb for e_i in range(len(elements))]

    # section of each bar
    def sec_of(b):
        tb = (b + 0.5) * bar
        for k, x in enumerate(sections or []):
            if x["start"] <= tb < x["end"]:
                return k
        return -1
    bar_sec = [sec_of(b) for b in range(nb)]

    # entry time of an element within its section (newest enters last)
    def entry(e_i, b):
        k = b
        while k > 0 and on[e_i, k - 1] and bar_sec[k - 1] == bar_sec[b]:
            k -= 1
        return k

    # pick what to pull back in every bar over the limit
    pick = np.zeros((len(elements), nb), bool)
    for b in range(nb):
        live = [e_i for e_i in range(len(elements)) if on[e_i, b]]
        over = len(live) - LIMIT
        if over <= 0:
            continue
        cand = [e_i for e_i in live if not elements[e_i]["protected"] and elements[e_i]["job"] not in ("lead", "foundation")]
        same_job = {j: sum(1 for e_i in live if elements[e_i]["job"] == j) for j in JOB_ORDER}

        def cost(e_i):
            e = elements[e_i]
            return (-(same_job[e["job"]] > 1),                      # a second part of the same kind goes first
                    -entry(e_i, b),                                 # then the newest entry (builds: one at a time)
                    e["depth"],                                     # then the one set furthest back
                    lvl[e_i, b],                                    # then the quietest
                    {"fills": 0, "pad": 1, "rhythm": 2}.get(e["job"], 3),
                    e["label"])
        for e_i in sorted(cand, key=cost)[:over]:
            pick[e_i, b] = True

    # keep each section's choice consistent: an element pulled back in most of a section's crowded bars is pulled
    # back in all of them; a one-bar blip is ignored
    moves = []
    off = {i: np.zeros(n) for i in range(len(tracks))}
    sec_ids = sorted(set(bar_sec))
    for k in sec_ids:
        bars = [b for b in range(nb) if bar_sec[b] == k]
        crowded = [b for b in bars if on[:, b].sum() > LIMIT]
        if len(crowded) < 2:
            continue
        for e_i, e in enumerate(elements):
            hits = [b for b in crowded if pick[e_i, b]]
            if len(hits) < max(2, 0.5 * len(crowded)):
                continue
            span = [b for b in crowded if on[e_i, b]]
            a_t, z_t = span[0] * bar, (span[-1] + 1) * bar
            where = (sections[k]["label"] if k >= 0 and sections else "")
            peak = int(max(on[:, b].sum() for b in crowded))
            b0 = span[0]
            live0 = [x for x in range(len(elements)) if on[x, b0]]
            if sum(1 for x in live0 if elements[x]["job"] == e["job"]) > 1:
                reason = "a second " + JOB_LABEL[e["job"]].lower() + " part playing at the same time"
            elif entry(e_i, b0) >= max(entry(x, b0) for x in live0):
                reason = "the last part to come in"
            else:
                reason = "the part that adds least here (set back and quieter)"
            why = f"{peak} elements at once; {reason}"
            moves.append(dict(kind="thin", element=e["label"], tracks=e["tracks"], start=round(a_t, 2),
                              end=round(z_t, 2), at=_mmss(a_t), to=_mmss(z_t), section=where, why=why,
                              db=DIP[mode]))
            if DIP[mode]:
                for b in span:
                    a, z = int(b * bar / dt), min(int((b + 1) * bar / dt), n)
                    for i in e["idx"]:
                        off[i][a:z] = np.minimum(off[i][a:z], DIP[mode])

    # fills belong in the gaps: a fill element sounding over the singing gets ducked while the lead sings
    if lead_act.any():
        for e in elements:
            if e["job"] != "fills" or e["protected"]:
                continue
            fa = np.zeros(n, bool)
            for i in e["idx"]:
                fa |= act[i]
            if not fa.any():
                continue
            over_lead = float((fa & lead_act).sum() / fa.sum())
            if over_lead < 0.35:
                continue
            moves.append(dict(kind="fill", element=e["label"], tracks=e["tracks"], start=0.0, end=round(n * dt, 2),
                              at="whole song", to="", section="",
                              why=f"plays over the lead vocal {over_lead * 100:.0f}% of the time - fills answer "
                                  f"in the gaps", db=FILL_DIP[mode]))
            if FILL_DIP[mode]:
                # duck in phrase-sized pieces (bridge gaps under half a bar so it doesn't flutter)
                sung = lead_act.copy()
                gap = int(0.5 * bar / dt)
                k = 0
                while k < n:
                    if not sung[k]:
                        j = k
                        while j < n and not sung[j]:
                            j += 1
                        if k > 0 and j < n and j - k <= gap:
                            sung[k:j] = True
                        k = j
                    else:
                        k += 1
                for i in e["idx"]:
                    off[i][sung] = np.minimum(off[i][sung], FILL_DIP[mode])

    # section overview and contrast notes
    secs = []
    for k in sec_ids:
        if k < 0 or not sections:
            continue
        bars = [b for b in range(nb) if bar_sec[b] == k]
        if not bars:
            continue
        cnt = [int(on[:, b].sum()) for b in bars]
        playing = [elements[e_i]["label"] for e_i in range(len(elements)) if on[e_i, bars].mean() >= 0.5]
        secs.append(dict(label=sections[k]["label"], kind=sections[k].get("kind", ""), at=_mmss(sections[k]["start"]),
                         typical=int(np.median(cnt)), peak=int(max(cnt)), elements=playing))
    notes = []
    if secs:
        intro = [s for s in secs if s["kind"] == "intro"]
        if intro and intro[0]["typical"] > 3:
            notes.append(f"The intro already has {intro[0]['typical']} elements - intros usually start sparse "
                         f"and let the song grow.")
        ch = [s for s in secs if s["kind"] == "chorus"]
        vs = [s for s in secs if s["kind"] == "verse"]
        if ch and vs and np.median([s["typical"] for s in ch]) <= np.median([s["typical"] for s in vs]):
            notes.append("The choruses carry no more elements than the verses - a lift usually comes from one more "
                         "element (or a verse that holds one back).")
        if len(ch) >= 2 and ch[-1]["typical"] <= max(s["typical"] for s in ch[:-1]) and ch[-1]["peak"] < LIMIT:
            notes.append(f"The last chorus ({ch[-1]['label']}) is no bigger than the earlier ones - the classic move "
                         f"is to hold one element back until the end.")
        if len(vs) >= 2 and vs[1]["typical"] <= vs[0]["typical"]:
            notes.append(f"{vs[1]['label']} has no more than {vs[0]['label']} - adding one element in the second "
                         f"verse keeps the song moving.")
    offsets = {tracks[i].name: off[i] for i in off if np.any(off[i] < -0.4)}
    for e in elements:
        for i in e["idx"]:
            recs[i]["element"] = e["label"]
    return dict(mode=mode, limit=LIMIT, elements=[{k: v for k, v in e.items() if k != "idx"} for e in elements],
                sections=secs, moves=moves, notes=notes, offsets=offsets)
