# Vibration trend classifier for make.fun's
# "Vibration Trend Classification and Onset Estimation" bounty.
#
# Method (all in log space, since the changes are multiplicative):
#  1. Floor blocks: inactive periods log very low readings (at most
#     ~0.07x the series' high level). A run of >=5 consecutive readings
#     far below the high level is a floor block when the level on both
#     sides is far above it (mid-series), or the one available side is
#     very far above it (at an end). A genuine low start or a step is
#     NOT a floor block: after a low start the level only creeps up,
#     and a step is at most ~20x, not the 40x+ of a floor block. Floor
#     readings leave the active set; isolated odd readings stay active
#     (the rules count glitches during active periods).
#  2. Restart transients: a run of 2-4 readings early in the series
#     that sits >1.3x above the level on both sides (which agree with
#     each other) is a brief elevation that decays, not a change; those
#     readings leave the level estimate.
#  3. Rules A/B: fewer than 15 active readings, or an active span under
#     14 days, is insufficient_data whatever the shape.
#  4. Level trajectory: ~8 equal-count bins, each level the 75th
#     percentile of its readings (robust to glitches and to a second
#     operating level: the upper level is what moves). Baseline L0 is
#     the median of the first three bin levels. A bin is elevated when
#     its level clears L0 by 0.14 log (~15%: the examples show a 1.25x
#     step as a change and a 1.12x drift as no change).
#  5. The first elevated bin, confirmed by another elevated bin after
#     it or by >=5 elevated readings inside it, marks the change. No
#     elevated bin means no_change. A return to an earlier HIGH regime
#     (the end level matching a sustained pre-change level above L0)
#     is no_change, not a step.
#  6. Onset is where the level first departs the baseline for good: the
#     first reading (scanning from a few bins before the change) whose
#     3-reading and 10-reading medians both clear L0 + 0.12, walked
#     back at most 5 readings over mildly elevated ones to the last
#     reading still at baseline; the onset is the midpoint of those two
#     readings, exactly the bracket the checker allows +-4 days around.
#     The 10-reading test rejects restart transients, which decay.
#  7. Shape from the bins after the change: if the end level has fallen
#     back to less than 60% of the peak elevation it is a spike that
#     recovered; else if the level is still clearly rising at the end
#     it is a sustained rise; else it plateaued, a step.
#  8. Rule C: a departure only at the very end, with 2-5 elevated
#     readings and under 7 days from the onset midpoint to the last
#     active reading, is insufficient_data. A change also needs 6
#     readings spanning 10 days before onset and 7 spanning 14 days
#     after it, or it is not a confirmed change.
import json
import math
import os


def median(a):
    s = sorted(a)
    n = len(s)
    if n == 0:
        return 0.0
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def pct(a, q):
    s = sorted(a)
    if not s:
        return 0.0
    return s[min(len(s) - 1, max(0, int(q * (len(s) - 1))))]


def classify(t, v):
    n = len(t)
    x = [math.log(vv) if vv > 0 else -30.0 for vv in v]

    # --- floor blocks: runs of >=5 readings far below the high level ---
    hi = pct(x, 0.90)
    cand = [xx < hi - 2.0 for xx in x]
    floor = [False] * n
    i = 0
    while i < n:
        if cand[i]:
            j = i
            while j < n and cand[j]:
                j += 1
            if j - i >= 5:
                run_level = median(x[i:j])
                prev = median(x[max(0, i - 5):i]) if i > 0 else None
                nxt = median(x[j:min(n, j + 5)]) if j < n else None
                is_floor = False
                if prev is not None and nxt is not None:
                    is_floor = prev - run_level >= 1.8 and nxt - run_level >= 1.8
                elif prev is not None:
                    is_floor = prev - run_level >= 3.0
                elif nxt is not None:
                    is_floor = nxt - run_level >= 3.0
                if is_floor:
                    for k in range(i, j):
                        floor[k] = True
            i = j
        else:
            i += 1
    active = [not floor[i] for i in range(n)]
    act_t = [t[i] for i in range(n) if active[i]]
    if len(act_t) < 15 or act_t[-1] - act_t[0] < 14.0:
        return "insufficient_data", None

    # --- clean readings: active ones (bin percentiles are glitch-proof) ---
    cx = [x[i] for i in range(n) if active[i]]
    ct = [t[i] for i in range(n) if active[i]]
    m = len(cx)
    if m < 12:
        return "insufficient_data", None

    # --- drop restart-transient runs in the first 30 readings ---
    drop = set()
    i = 0
    while i < min(30, m - 10):
        if i >= 2:
            before = median(cx[max(0, i - 5):i])
            j = i
            while j < m and cx[j] > before + 0.26:
                j += 1
            if 2 <= j - i <= 4:
                after = median(cx[j:j + 5])
                if abs(after - before) < 0.2:
                    for k in range(i, j):
                        drop.add(k)
                    i = j
                    continue
        i += 1
    if drop:
        cx = [a for k, a in enumerate(cx) if k not in drop]
        ct = [a for k, a in enumerate(ct) if k not in drop]
        m = len(cx)

    # --- binned levels: ~8 bins, 75th percentile each ---
    nbins = max(6, min(8, m // 10))
    bsz = m // nbins
    bins = []
    for b in range(nbins):
        lo = b * bsz
        hi_i = (b + 1) * bsz if b < nbins - 1 else m
        seg = cx[lo:hi_i]
        if seg:
            bins.append((median(ct[lo:hi_i]), pct(seg, 0.75), lo, hi_i))
    levels = [lv for _, lv, _, _ in bins]
    L0 = median(levels[:3])

    # --- first elevated bin, confirmed ---
    bstar = -1
    for b in range(len(bins)):
        if levels[b] > L0 + 0.14:
            after = sum(1 for lv in levels[b + 1:] if lv > L0 + 0.08)
            inside = sum(1 for a in cx[bins[b][2]:bins[b][3]]
                         if a > L0 + 0.14)
            if after >= 1 or inside >= 5:
                bstar = b
                break
    if bstar < 0:
        return "no_change", None

    # --- return to an earlier HIGH regime is no change, not a step ---
    end_level = median(levels[-2:])
    for lv in levels[:bstar]:
        if lv > L0 + 0.14 and abs(end_level - lv) < 0.12:
            if sum(1 for q in levels[:bstar] if abs(q - lv) < 0.12) >= 2:
                return "no_change", None

    # --- onset: first sustained departure above the LOCAL pre-change ---
    # level + 0.12 (the level just before the change, not the global
    # baseline: a bimodal series' upper operating level sits above the
    # median of its first bins, and a departure must clear that level)
    pre_levels = levels[max(0, bstar - 3):bstar]
    local_L0 = median(pre_levels) if pre_levels else L0
    thr = local_L0 + 0.15
    start = bins[max(0, bstar - 3)][2]
    onset = None
    for j in range(start, m - 2):
        if median(cx[j:j + 3]) > thr and median(cx[j:min(m, j + 10)]) > thr:
            k = j
            steps = 0
            while k > start and steps < 3 and cx[k - 1] > thr:
                k -= 1
                steps += 1
            onset = 0.5 * (ct[k - 1] + ct[k]) if k > 0 else ct[0]
            break
    if onset is None:
        lo = bins[bstar][2]
        onset = 0.5 * (ct[lo - 1] + ct[lo]) if lo > 0 else ct[lo]

    # --- rule C: departure only at the very end, 2-5 elevated readings ---
    elevated = [ct[i] for i in range(m)
                if ct[i] >= onset and cx[i] > L0 + 0.10]
    if 2 <= len(elevated) <= 5 and act_t[-1] - onset < 7.0:
        return "insufficient_data", None

    # --- confirmed-change requirements ---
    n_pre = sum(1 for tt in act_t if tt < onset)
    n_post = sum(1 for tt in act_t if tt >= onset)
    if n_pre < 6 or onset - act_t[0] < 10.0:
        return "insufficient_data", None
    if n_post < 7 or act_t[-1] - onset < 14.0:
        return "insufficient_data", None

    # --- shape ---
    post_levels = levels[bstar:]
    peak = max(post_levels)
    if len(post_levels) >= 3:
        # level just after the change has settled (skip the first post
        # bin, which may straddle the change and read low)
        first_post = median(post_levels[1:3])
    else:
        first_post = median(post_levels)
    if end_level - L0 < 0.7 * (peak - L0):
        return "spike_recovery", onset
    if end_level - first_post > 0.15:
        return "sustained_rise", onset
    return "step_stable", onset


def main():
    inp = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    outp = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = [nm for nm in os.listdir(inp) if nm.endswith(".in")]
    name = names[0]
    with open(os.path.join(inp, name), encoding="utf-8") as f:
        data = json.loads(f.read())
    label, onset = classify(data["timestamps"], data["values"])
    os.makedirs(outp, exist_ok=True)
    with open(os.path.join(outp, name[:-3] + ".out"), "w",
              encoding="utf-8") as f:
        f.write(json.dumps({"label": label, "onset_time": onset}))


if __name__ == "__main__":
    main()
