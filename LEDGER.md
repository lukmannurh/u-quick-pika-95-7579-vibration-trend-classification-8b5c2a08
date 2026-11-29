# LEDGER — u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08

- Competition: **Vibration Trend Classification and Onset Estimation**
- Slug: `u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08`
- Account: make.fun **@lukman-nur-hakim**
- Prize: **$20** · Deadline: **6 Dec 2026 21:00 WIB** (2026-12-06T14:00:00Z)
- Final phase: 10 hidden tests, 1.2 s cap per case; score = passed cases (100 pts total);
  ties → smaller compressed size, then earlier receipt. Prize needs ≥ 1 hidden pass.
- Quota (competition.yaml `max_per_day: 5`; skill tier table 3/day high-risk / 5/day
  medium-risk; hard limit 20/competition): **0 submissions used so far**.
  Remaining: **3 (conservative) / 5**, minus 1 reserved for the final version →
  **2–4 usable slots before the final**.
- Submission rule: Force_Last (only the last submission counts).
- This entry was built, NOT submitted. Parent bundles + submits.

## Build

- Version: **v1** — `main.py` (single file, Python 3.13 stdlib only, deterministic).
- Algorithm (log10 values throughout): floor detection (8 largest log-gaps, first
  passing interleaving/density/ratio tests; gap > 1.2 always splits; upper cluster
  must have ≥ 5 readings) → glitch removal (isolated singles + adjacent pairs
  > 0.5 log from agreeing neighbours) → burst filter (runs > median + 0.5 log,
  ≤ 2 readings, ≤ 1.5 days, clean neighbours) → rules A/B (insufficient_data) →
  1-day binning + moving-median smoothing (±4 d) → spike check first (peak − B0
  ≥ 0.15, recovery, sustained 2-bin crossing, ≥ 3 supporting readings) →
  changepoint search on smoothed series (step vs hinge, O(1) per candidate via
  prefix sums) → step onset (earliest sustained crossing of (B0+B1)/2 in raw
  readings, midpoint of straddling pair) / rise onset (kink model + cycle rule:
  if smoothed value at kink ≥ B0 + 0.05, prefer the B0 + 0.10 sustained crossing
  within 8 days after) → confirmation (≥ 6 pre-onset readings spanning ≥ 10 d,
  ≥ 7 post-onset spanning ≥ 14 d) → tail check (rule C) → otherwise no_change.
- Files in this entry dir:
  - `main.py` — the entry (classifier + I/O wrapper; reads `MAKEFUN_INPUT_DIR`,
    default `/input`; writes matching `.out` to `MAKEFUN_OUTPUT_DIR`, default
    `/output`).
  - `LICENSE` — MIT.
  - `LEDGER.md` — this file.
- Build note (29 Nov 2026): the scratch prototypes in `/tmp/vib/` were lost when
  the VM restarted and wiped `/tmp`. proto6 was rebuilt from the written spec and
  re-validated 8/8 on dev before being written here as `main.py`. Scratch copies
  kept at `~/workspace/.tmp/vib/` (proto6.py, synth.py, run_dev.py).

## Grading (local, 29 Nov 2026)

### Public dev tests (real checker: `node examples/reference/checker/main.ts`)
- **8/8 PASS** — dev-1 sustained_rise 42.5 (true 42.0869), dev-2 no_change,
  dev-3 insufficient_data, dev-4 step_stable 73.96 (true 74.088),
  dev-5 no_change, dev-6 step_stable 50.83 (true 50.9925),
  dev-7 spike_recovery 38.75 (true 38.9931), dev-8 no_change.
- End-to-end via `main.py` with `MAKEFUN_INPUT_DIR`/`MAKEFUN_OUTPUT_DIR` env
  vars: 8/8 PASS.

### Synthetic suite (reconstructed generator, seed 20261129, 50 cases, 10/label)
- **42/50**: sustained_rise 2/10, step_stable 10/10, spike_recovery 10/10,
  no_change 10/10, insufficient_data 10/10.
- All 8 failures are sustained_rise **onset** errors on slow/accelerating shapes
  (kink model lands early on pre-onset drift/cycles, or late on accel rises whose
  departure is invisible for ~20+ days after true onset). A hinge-tau variant
  scored 45/50 on synthetics but **broke dev-1** (onset 33.5 vs true 42.09), so
  the kink + cycle rule (which nails dev-1) was kept. The hidden rises are
  expected to resemble dev-1 (strong, judgeable) more than the harshest synthetic
  shapes; a weak/slow rise remains the known risk.

### Determinism (two runs of main.py on the 8 dev cases, sha256 of outputs)
- Identical across both runs. Hashes (run 1 = run 2):
  - dev-1.out `5363f359734397f7f5ed1acd4f5318c369e57244a38644c029c251abfdc79907`
  - dev-2.out `95d483b6c873582c7e20b6f26367f46ae7a876b0122cd9bb4d9fdc213a965775`
  - dev-3.out `13dd0092c1d25fd69fc04d4c5cc4e5fed4a62c8af26a6d2006a23b41fcb465d8`
  - dev-4.out `a4ec27493c2e403f5dbc2dd361cdb9e3616c198a8b1f388a58486898cff92ea4`
  - dev-5.out `95d483b6c873582c7e20b6f26367f46ae7a876b0122cd9bb4d9fdc213a965775`
  - dev-6.out `e744d7d490412365fc8eb38b3904abf580b123c7a9676bbb91696de23a4f943d`
  - dev-7.out `5015efbbb8c2f47075c470068c55a87a7fcdd8e9c03eda7199ee41b7af1b461f`
  - dev-8.out `95d483b6c873582c7e20b6f26367f46ae7a876b0122cd9bb4d9fdc213a965775`
  - (dev-2/5/8 share a hash: all output `{"label": "no_change", "onset_time": null}`.)

### Runtime (cap 1.2 s per case)
- n=24,404 over 3,650 days (step case): **0.181 s**, onset 1799.96 vs true 1800.
- Two dense n=30,000 cases over 90 days (no_change + rise): **0.314 s total**,
  rise onset 39.5 vs true 40. Well inside the cap.

## Verdict
- **Worth submitting: YES.** 8/8 on the public tests with the real checker,
  deterministic, fast, all non-rise labels 10/10 on synthetics. Main risk is
  onset accuracy on slow/accelerating rises (2 of the 10 hidden cases).
- Submissions used: **0**. Slots remaining: **3 conservative / 5** (1 reserved
  for the final version).
