# passes.py large-groups-16-passes

2026-12-25 23:50, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 12333 MiB | 172.5 ms | TZS0 45.9 C and TZS1 44.9 C after 117 s |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## Whole passes

| Way | Tokens | Large groups, ms | Small groups, ms | Loss, ms |
|---|---|---|---|---|
| as usual | 8 | 173.2 (172.8 to 173.5) | 181.6 (181.5 to 181.8) | -8.5 |
| as usual | 16 | 258.5 (258.2 to 258.7) | 206.8 (206.7 to 206.9) | +51.7 |
| without merged steps | 8 | 177.3 (176.6 to 178.0) | 185.6 (185.6 to 185.6) | -8.3 |
| without merged steps | 16 | 261.9 (261.7 to 262.2) | 209.2 (208.1 to 210.2) | +52.8 |
| every step alone | 8 | 181.9 (181.1 to 182.6) | 190.1 (189.9 to 190.3) | -8.3 |
| every step alone | 16 | 266.8 (266.6 to 267.0) | 216.9 (216.9 to 216.9) | +49.9 |
| both | 8 | 185.5 (185.3 to 185.7) | 196.7 (196.1 to 197.3) | -11.2 |
| both | 16 | 271.3 (271.3 to 271.3) | 221.0 (220.0 to 221.9) | +50.3 |

Means of two programs with 12 passes each, in brackets both of them. Negative: large groups are faster.

- **Without merged steps:** 102% of the loss is left, so that is not its cause.
- **Every step alone:** 97% of the loss is left, so that is not its cause.
- **Both:** 97% of the loss is left, so that is not its cause.

## Every step alone: which matrices lose?

| Rows | Large groups, ms | Small groups, ms | Loss, ms |
|---|---|---|---|
| 32 | 2.6 | 5.4 | -2.8 |
| 1024 | 2.7 | 2.4 | +0.3 |
| 4096 | 83.2 | 68.1 | +15.2 |
| 8192 | 34.1 | 26.3 | +7.8 |
| 12288 | 95.8 | 66.9 | +29.0 |
| 248320 | 26.6 | 25.9 | +0.7 |

A pass of 16 tokens, by the clock of the graphics unit. The word table has its own row, and it always runs in small groups.
