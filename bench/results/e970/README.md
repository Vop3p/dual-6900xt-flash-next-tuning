# E970 - production build strata-0217i8r (0217i8 + patches/strata/0007), 2026-11-30

- `benchmark/O1 R1 O2 R2/`: `bench/benchmark.py` (4K / 16K / 32K / 128K, two runs each, parallel 1) on the production 256k json, the same binary,
  O = `STRATA_DP_ROOM_ROPE_SHARE=0`, R = `1` (as in production), in the order O1 R1 O2 R2. `summary.json` is the script's output; `config.json`
  the engine config as run (home folder replaced with `<user>`).

  | prompt tok/s (median) | 4K | 16K | 32K | 128K |
  |---|---|---|---|---|
  | O1 | 1,340 | 2,423 | 2,803 | 3,261 |
  | R1 | 1,331 | 2,630 | 2,929 | 3,298 |
  | O2 | 1,331 | 2,394 | 2,780 | 3,239 |
  | R2 | 1,334 | 2,632 | 2,926 | 3,290 |

  Decode medians on the R side: 98.4-102.3 (4K), 109.2-112.9 (16K), 102.5-105.5 (32K), 95.3-97.9 (after 128K). 0 stalls.
- `2026-11-30-standard-2x-rx-6900-xt-cbaab89f/`: Strata's standard benchmark on the same build (two cards), the folder as sent upstream in #7543.
