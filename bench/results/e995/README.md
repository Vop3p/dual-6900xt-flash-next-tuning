# E995 - production build strata-0217dec (0217i8r + patches/strata/0008 + lookup 8 + LOOKUP_RUN), 2026-12-02

- `2026-12-02-standard-2x-rx-6900-xt-532587b2/`: Strata's standard benchmark on the frozen production 256k json as it runs
  (pictures on, `--batch-mtp`, parallel 2). 21/21 requests, sanity **12/12**, concurrency 3 rounds × 4 requests 0 failed
  (82.8 / 111.5 / 114.2 tok/s), **0 stalls**; prompt 4K / 16K 1,383.5 / 2,604.7 tok/s, decode short / 4K / 16K 93.8 / 88.4 / 81.2.
  "Nonconforming" only because a local build has no upstream commit. `engine-config.json` and `engine.log` with the home folder
  replaced by `<user>`.
- `benchmark-128k/`: `bench/benchmark.py`, one 131,072-token prompt on the same config: read in 39.9 s (3,284 tok/s), decode 87.2, 0 stalls.
- Not published: E995a (bitwise gate with a reproducible recipe) and E996 (old vs new production) replay requests recorded on
  this machine, so only their numbers are given (see `patches/strata/README.md`, section 0008, and `docs/linux-history.md`).

| E996: 0217dec (N) against 0217i8r (O), parallel 1, no pictures | O1 | N1 | N2 | O2 | N / O |
|---|---|---|---|---|---|
| four edit tasks, summed decode tok/s | 142.2 | 187.2 | 188.2 | 142.9 | +31.7% (pairs +31.6 / +31.7%) |
| two plain prompts, decode tok/s | 75.8 / 100.1 | 77.8 / 106.1 | 75.2 / 105.3 | 78.0 / 104.7 | ~+1% (noise) |
| 24 real requests, tokens per engine ms | 0.0930 | 0.0955 | 0.0953 | 0.0948 | +1.6% (pairs +2.7 / +0.5%) |
| 24 real requests, ms per window · tokens per window | 22.76 · 2.12 | 22.84 · 2.18 | 22.81 · 2.18 | 22.63 · 2.15 | per window ~+0.5%, tokens per window +2% |
| 7 long prompts, summed read ms | 68,461 | 68,718 | 68,763 | 68,747 | flat |
