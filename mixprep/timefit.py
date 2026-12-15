"""Fit in time: check how the parts add up moment by moment, not just on average.

The core (lead vocal, kick, snare, bass, the key instrument - everything placed Front) is the bed.
Everything else has to fit around it in every moment:
  * backing-vocal stacks that sing together stay under the lead,
  * supporting parts that play together don't cover the lead's 1-4 kHz or out-shout the core,
  * sudden jumps at starts and stops are listed so they can be checked.
Works on the per-frame band levels already measured for each track (~40 ms frames).
"""
import math

import numpy as np

from .analysis import BAND_CENTERS

PRESENCE = (BAND_CENTERS >= 1000) & (BAND_CENTERS <= 4000)
BODY = (BAND_CENTERS >= 150) & (BAND_CENTERS <= 6000)


def _db(x):
    return 10 * np.log10(np.maximum(x, 1e-30))


def _frames(tracks):
    n = min(t.band_db.shape[1] for t in tracks)
    return n


def _mmss(sec):
    return f"{int(sec // 60)}:{int(sec % 60):02d}"


def fit(tracks, recs, st, prio_label):
    n = _frames(tracks)
    if n < 20:
        return dict(actions=[], moments=[], stats={})
    dt = tracks[0].frame_dt
    lin = [10 ** (t.band_db[:, :n] / 10) for t in tracks]      # band power per frame, before faders

    def gain(i):
        return 10 ** (recs[i]["fader_db"] / 10)

    def active(i):
        return tracks[i].frame_active[:n]

    names = [t.name for t in tracks]
    lead = [i for i, t in enumerate(tracks) if t.role == "lead_vocal"]
    bgv = [i for i, t in enumerate(tracks) if t.role in ("bgv", "choir") and not recs[i].get("protected")]
    core = [i for i, t in enumerate(tracks) if prio_label(t) == "Front" or recs[i].get("protected") or t.role in
            ("lead_vocal", "kick", "snare", "bass", "drums")]          # Protected parts are core: never trimmed
    support = [i for i in range(len(tracks)) if i not in core and i not in bgv]
    actions, stats = [], {}
    trims = {}

    def trim(i, db_, why):
        recs[i]["fader_db"] = round(recs[i]["fader_db"] + db_, 1)
        trims[i] = trims.get(i, 0.0) + db_
        recs[i]["notes"].append(f"Fader {db_:+.1f} dB: {why}")

    gap = {"Upfront": 6.0, "Balanced": 4.5, "Blended": 3.0}.get(st.get("vocal"), 6.0)

    # 1) backing-vocal stacks under the lead, in the moments they sing together
    if lead and bgv:
        L = lead[0]
        lead_body = lin[L][BODY].sum(axis=0) * gain(L)
        lead_on = active(L) & (lead_body > np.percentile(lead_body[active(L)], 30) if active(L).any() else False)
        count = np.sum([active(i) for i in bgv], axis=0)
        stats["max_bgv_at_once"] = int(count.max())
        if count.max() > 0:
            k = int(np.argmax(count))
            stats["max_bgv_time"] = _mmss(k * dt)
        for _ in range(3):
            bsum = np.sum([lin[i][BODY].sum(axis=0) * gain(i) for i in bgv], axis=0)
            both = lead_on & (count > 0)
            if both.sum() < 10:
                break
            over = _db(bsum[both]) - _db(lead_body[both])
            p90 = float(np.percentile(over, 90))
            need = p90 + gap
            if need <= 0.5:
                break
            for i in bgv:
                trim(i, -round(need, 1), f"stack of up to {int(count.max())} backing vocals kept ~{gap:.0f} dB under "
                                         f"the lead where they sing together")
            actions.append(f"Backing-vocal stack: up to {int(count.max())} parts sing at once "
                           f"(most at {stats.get('max_bgv_time', '?')}); whole group lowered {need:.1f} dB so the stack "
                           f"stays ~{gap:.0f} dB under the lead")
        # stacks singing without the lead: keep them from jumping above where the lead normally sits
        alone = (count > 0) & ~lead_on
        if alone.sum() > 20 and active(L).any():
            bsum = np.sum([lin[i][BODY].sum(axis=0) * gain(i) for i in bgv], axis=0)
            ref = float(np.percentile(_db(lead_body[active(L)]), 70))
            peak = float(np.percentile(_db(bsum[alone]), 95))
            if peak > ref + 1.0:
                stats["stack_alone_over_db"] = round(peak - ref, 1)
                actions.append(f"Backing vocals singing on their own reach {peak - ref:.1f} dB above the lead's usual "
                               f"level - fine as a moment, but ride them down there if they jump out")

    # 2) supporting parts must not cover the lead's 1-4 kHz, nor out-shout the core, in the moments they overlap
    def support_sum(band_mask, idx):
        return np.sum([lin[i][band_mask].sum(axis=0) * gain(i) for i in idx], axis=0) if idx else np.zeros(n)

    order_back = sorted(support, key=lambda i: (prio_label(tracks[i]) != "Back", recs[i]["fader_db"] * -1))
    if lead:
        L = lead[0]
        for _ in range(12):
            lp = lin[L][PRESENCE].sum(axis=0) * gain(L)
            on = active(L) & (lp > np.percentile(lp[active(L)], 30))
            if on.sum() < 10:
                break
            sp = support_sum(PRESENCE, support)
            over = _db(sp[on]) - _db(lp[on])
            p90 = float(np.percentile(over, 90))
            target = -gap + 1.0
            if p90 <= target:
                stats["lead_clear_db"] = round(-p90, 1)
                break
            # who fills the lead's presence range in those moments?
            share = {i: float(np.mean((lin[i][PRESENCE].sum(axis=0) * gain(i))[on] / (sp[on] + 1e-30))) for i in support}
            cands = [i for i in sorted(share, key=lambda i: -share[i]) if share[i] > 0.1 and trims.get(i, 0) > -4]
            if not cands:
                stats["lead_clear_db"] = round(-p90, 1)
                break
            i = cands[0]
            trim(i, -1.0, "it covers the lead vocal's 1-4 kHz in the moments they play together")
            actions.append(f"Lead vocal kept clear: {names[i]} lowered (it fills the lead's 1-4 kHz while they overlap)")
    core_sum = support_sum(BODY, core)
    core_on = core_sum > np.percentile(core_sum, 40)
    for _ in range(12):
        ss = support_sum(BODY, support)
        if core_on.sum() < 10 or not support:
            break
        over = _db(ss[core_on]) - _db(core_sum[core_on])
        p90 = float(np.percentile(over, 90))
        if p90 <= -2.0:
            stats["core_clear_db"] = round(-p90, 1)
            break
        share = {i: float(np.mean((lin[i][BODY].sum(axis=0) * gain(i))[core_on] / (ss[core_on] + 1e-30)))
                 for i in support}
        cands = [i for i in order_back if share.get(i, 0) > 0.08 and trims.get(i, 0) > -4]
        cands.sort(key=lambda i: (prio_label(tracks[i]) != "Back", -share[i]))
        if not cands:
            break
        i = cands[0]
        trim(i, -1.0, "supporting parts together were covering the core in the moments they all play")
        actions.append(f"Core kept on top: {names[i]} lowered (supporting parts together were as loud as the core)")

    # 2b) low-end budget: only kick and bass own 40-150 Hz; cello, low keys, toms... stay well under them there
    LOWB = (BAND_CENTERS >= 40) & (BAND_CENTERS <= 150)
    owners = [i for i, t in enumerate(tracks) if t.role in ("kick", "bass", "drums") and not recs[i].get("helper_bass")]
    others = [i for i, t in enumerate(tracks) if i not in owners and t.role not in ("toms",)]
    if owners and others:
        own = np.sum([lin[i][LOWB].sum(axis=0) * gain(i) for i in owners], axis=0)
        on = own > np.percentile(own, 40)
        shelf = {}
        for _ in range(8):
            def low_of(i):
                cut = 10 ** (shelf.get(i, 0.0) / 10)
                return lin[i][LOWB].sum(axis=0) * gain(i) * cut
            oth = np.sum([low_of(i) for i in others], axis=0)
            if on.sum() < 10:
                break
            p90 = float(np.percentile(_db(oth[on]) - _db(own[on]), 90))
            if p90 <= -6.0:
                break
            share = {i: float(np.mean(low_of(i)[on] / (oth[on] + 1e-30))) for i in others}
            cands = [i for i in sorted(share, key=lambda i: -share[i]) if share[i] > 0.1 and shelf.get(i, 0) > -6]
            if not cands:
                break
            shelf[cands[0]] = shelf.get(cands[0], 0) - 2.0
        for i, g in shelf.items():
            recs[i]["eq_candidates"].append(dict(freq=150, gain=g, q=0.7, shelf=True, prio=71, locked=True,
                                                 why="Low-end budget: kick and bass own 40-150 Hz in the moments "
                                                     "they play together"))
            actions.append(f"Low end kept for kick/bass: {names[i]} gets a {g:.0f} dB low shelf at 150 Hz")

    # 3) moments to check: sudden jumps in the whole mix (starts after stops, stacks entering, big hits)
    total = np.sum([lin[i][BODY].sum(axis=0) * gain(i) for i in range(len(tracks))], axis=0)
    w = max(int(0.3 / dt), 1)
    sm = np.convolve(total, np.ones(w) / w, mode="same")
    lv = _db(sm)
    step = max(int(0.6 / dt), 1)
    jumps = lv[step:] - lv[:-step]
    floor = np.percentile(lv[lv > lv.max() - 40], 25) - 6        # below this, the song is (nearly) silent
    jumps = np.where(lv[:-step] > floor, jumps, 0.0)               # a start from silence isn't a problem
    moments = []
    used = np.zeros(len(jumps), bool)
    for k in np.argsort(-jumps):
        if jumps[k] < 6.0 or len(moments) >= 8:
            break
        if used[max(0, k - int(4 / dt)):k + int(4 / dt)].any():
            continue
        used[k] = True
        a, b = k, k + step
        rise = {i: float(lin[i][BODY].sum(axis=0)[b] * gain(i) - lin[i][BODY].sum(axis=0)[a] * gain(i))
                for i in range(len(tracks))}
        top = sorted(rise, key=lambda i: -rise[i])[:3]
        who = ", ".join(names[i] for i in top if rise[i] > 0)
        moments.append(dict(time=_mmss(b * dt), jump_db=round(float(jumps[k]), 1), tracks=who))
    moments.sort(key=lambda m: m["time"])
    # collapse repeated action lines
    seen, uniq = {}, []
    for a_ in actions:
        seen[a_] = seen.get(a_, 0) + 1
    for a_, c in seen.items():
        uniq.append(a_ + (f" (x{c}, -{c} dB)" if c > 1 and "lowered (" in a_ else ""))
    return dict(actions=uniq, moments=moments, stats=stats)
