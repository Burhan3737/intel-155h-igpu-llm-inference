# passes.py large-groups-16-steps

2026-12-25 23:43, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 12234 MiB | 172.6 ms | TZS0 44.9 C and TZS1 44.9 C after 72 s |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## Single matrices, plain programs

| Rows x columns | Tokens | Large groups, ms | Small groups, ms | Loss, ms | Loss | Inputs, KB |
|---|---|---|---|---|---|---|
| 12288 x 2048 | 8 | 0.445 | 0.440 | +0.005 | +1.1% | 18 |
| 12288 x 2048 | 16 | 0.762 | 0.523 | +0.239 | +45.7% | 37 |
| 12288 x 4096 | 8 | 0.869 | 0.895 | -0.026 | -2.9% | 37 |
| 12288 x 4096 | 16 | 1.570 | 1.092 | +0.478 | +43.8% | 74 |
| 4096 x 4096 | 8 | 0.293 | 0.314 | -0.020 | -6.5% | 37 |
| 4096 x 4096 | 16 | 0.512 | 0.366 | +0.145 | +39.7% | 74 |
| 4096 x 12288 | 8 | 0.855 | 0.945 | -0.091 | -9.6% | 111 |
| 4096 x 12288 | 16 | 1.610 | 1.418 | +0.191 | +13.5% | 221 |

Means of two runs. Negative: large groups are faster.

**Plain programs have the loss, too** (+43.8%). With 2048 columns, it is 0.50 times as large, and with 4096 rows of 12288 columns 0.40 times. **No single cause fits.**
