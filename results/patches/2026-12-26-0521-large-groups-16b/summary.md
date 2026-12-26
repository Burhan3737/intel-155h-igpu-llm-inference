# passes.py large-groups-16b

2026-12-26 05:26, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 12689 MiB | 174.0 ms | TZS0 50.9 C and TZS1 42.9 C after 29 s |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## Single matrices, ms

| Rows x columns | Tokens | large, 1 row | large, 2 rows | large, 4 rows | small, 1 row | small, 2 rows |
|---|---|---|---|---|---|---|
| 4096 x 1024 | 8 | 0.1327 | 0.0761 | 0.0499 | 0.0860 | 0.0555 |
| 4096 x 1024 | 9 | 0.1457 | 0.0834 | 0.0665 | 0.0938 | 0.0605 |
| 4096 x 1024 | 10 | 0.1616 | 0.0914 | 0.0745 | 0.1026 | 0.0662 |
| 4096 x 1024 | 12 | 0.1919 | 0.1064 | 0.0876 | 0.1205 | 0.0740 |
| 4096 x 1024 | 14 | 0.2186 | 0.1220 | 0.1129 | 0.1368 | 0.0835 |
| 4096 x 1024 | 16 | 0.2503 | 0.1379 | 0.1686 | 0.1548 | 0.0942 |
| 8192 x 512 | 8 | 0.1358 | 0.0820 | 0.0564 | 0.0833 | 0.0546 |
| 8192 x 512 | 16 | 0.2581 | 0.1475 | 0.1927 | 0.1517 | 0.0943 |
| 2048 x 2048 | 8 | 0.1327 | 0.0751 | 0.0481 | 0.0874 | 0.0547 |
| 2048 x 2048 | 16 | 0.2485 | 0.1361 | 0.2452 | 0.1609 | 0.0937 |
| 12288 x 4096 | 8 | 1.4966 | 0.8783 | 0.8565 | 0.9782 | 0.8988 |
| 12288 x 4096 | 16 | 2.9302 | 1.5850 | 2.5776 | 1.8142 | 1.1033 |

Means of 1 rounds. All matrices except the last fit into the cache of 4 MB.

## Verdict

| | gate | large step | small step | one row | width | Verdict |
|---|---|---|---|---|---|---|
| Round 1 | 1.46 | 1.10 | 1.09 | 1.62 | 1.08 | The size of the shared memory is not the cause, so the compiled loop is left |
| Mean | 1.46 | 1.10 | 1.09 | 1.62 | 1.08 | The size of the shared memory is not the cause, so the compiled loop is left |

**Open, because the rounds do not agree or one is missing.**

## Single matrices, ms

| Rows x columns | Tokens | large, 1 row | large, 2 rows | large, 4 rows | small, 1 row | small, 2 rows |
|---|---|---|---|---|---|---|
| 4096 x 1024 | 8 | 0.1331 | 0.0760 | 0.0507 | 0.0860 | 0.0553 |
| 4096 x 1024 | 9 | 0.1453 | 0.0832 | 0.0666 | 0.0938 | 0.0606 |
| 4096 x 1024 | 10 | 0.1621 | 0.0916 | 0.0745 | 0.1029 | 0.0661 |
| 4096 x 1024 | 12 | 0.1911 | 0.1065 | 0.0878 | 0.1201 | 0.0743 |
| 4096 x 1024 | 14 | 0.2185 | 0.1216 | 0.1128 | 0.1369 | 0.0836 |
| 4096 x 1024 | 16 | 0.2503 | 0.1383 | 0.1688 | 0.1543 | 0.0943 |
| 8192 x 512 | 8 | 0.1359 | 0.0821 | 0.0571 | 0.0835 | 0.0548 |
| 8192 x 512 | 16 | 0.2581 | 0.1475 | 0.1921 | 0.1517 | 0.0958 |
| 2048 x 2048 | 8 | 0.1322 | 0.0750 | 0.0482 | 0.0877 | 0.0546 |
| 2048 x 2048 | 16 | 0.2492 | 0.1366 | 0.2447 | 0.1602 | 0.0938 |
| 12288 x 4096 | 8 | 1.4976 | 0.8776 | 0.8582 | 0.9769 | 0.8987 |
| 12288 x 4096 | 16 | 2.9287 | 1.5766 | 2.5454 | 1.8123 | 1.0941 |

Means of 2 rounds. All matrices except the last fit into the cache of 4 MB.

## Verdict

| | gate | large step | small step | one row | width | Verdict |
|---|---|---|---|---|---|---|
| Round 1 | 1.46 | 1.10 | 1.09 | 1.62 | 1.08 | The size of the shared memory is not the cause, so the compiled loop is left |
| Round 2 | 1.47 | 1.09 | 1.10 | 1.63 | 1.08 | The size of the shared memory is not the cause, so the compiled loop is left |
| Mean | 1.47 | 1.09 | 1.09 | 1.62 | 1.08 | The size of the shared memory is not the cause, so the compiled loop is left |

**The size of the shared memory is not the cause, so the compiled loop is left.**
