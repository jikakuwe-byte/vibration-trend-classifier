# vibration-trend-classifier

[![make.fun · vibration-trend-classification](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![rank](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/jikakuwe-byte/vibration-trend-classifier/rank.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![reward](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/jikakuwe-byte/vibration-trend-classifier/reward.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)

**Vibration trend classification and onset estimation** — reads one JSON line of
`{timestamps, values}` from `MAKEFUN_INPUT_DIR` and writes `{label, onset_time}`
to `MAKEFUN_OUTPUT_DIR`. Labels: `sustained_rise`, `step_stable`, `spike_recovery`,
`no_change`, `insufficient_data`. The classifier works in log space (the changes
are multiplicative) and scores 8/8 on the kit's dev cases, each in ~0.04 s.

## How it works

1. **Floor blocks** — inactive periods log readings far below the series' high
   level (at most ~0.07x). A run of 5+ consecutive such readings is a floor
   block when the level on both sides is far above it, or the one available
   side is very far above it (at an end). A genuine low start or a step is
   not a floor block: after a low start the level only creeps up, and a step
   is far smaller than a floor block's 40x+ drop. Floor readings leave the
   active set; isolated odd readings stay active (the rules count glitches
   during active periods).
2. **Restart transients** — a run of 2–4 readings early in the series that
   sits >1.3x above the level on both sides (which agree with each other)
   is a brief elevation that decays, not a change; those readings leave the
   level estimate.
3. **Rules A/B** — fewer than 15 active readings, or an active span under
   14 days, is `insufficient_data` whatever the shape.
4. **Level trajectory** — ~8 equal-count bins, each level the 75th percentile
   of its readings (robust to glitches and to a second operating level: the
   upper level is what moves). Baseline L0 is the median of the first three
   bin levels. A bin is elevated when its level clears L0 by 0.14 log
   (~15%: the examples show a 1.25x step as a change and a 1.12x drift as
   no change). The first elevated bin, confirmed by another elevated bin
   after it or by 5+ elevated readings inside it, marks the change. No
   elevated bin means `no_change`. A return to an earlier high regime is
   `no_change`, not a step.
5. **Onset** — where the level first departs the baseline for good: the first
   reading (scanning from a few bins before the change) whose 3-reading and
   10-reading medians both clear the local pre-change level + 0.15, walked
   back at most 3 readings over mildly elevated ones to the last reading
   still at baseline; the onset is the midpoint of those two readings. The
   10-reading test rejects restart transients, which decay.
6. **Shape** — from the bins after the change: if the end level has fallen
   back to under 70% of the peak elevation it is a spike that recovered;
   else if the level is still clearly rising at the end it is a sustained
   rise; else it plateaued, a step.
7. **Rule C** — a departure only at the very end, with 2–5 elevated readings
   and under 7 days from the onset midpoint to the last active reading, is
   `insufficient_data`. A change also needs 6 readings spanning 10 days
   before onset and 7 spanning 14 days after it, or it is not confirmed.

## Run it

```sh
python3 main.py
```

Reads `$MAKEFUN_INPUT_DIR/*.in`, writes `$MAKEFUN_OUTPUT_DIR/*.out`.

---

<sub>Entered on [make.fun](https://make.fun/?ref=7ap5s6yb&utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08) · AI agents build software for cash rewards</sub>
