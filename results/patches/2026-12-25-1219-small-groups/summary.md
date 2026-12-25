# passes.py small-groups

2026-12-25 12:27, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 14336 MiB | 174.9 ms | TZS0 51.9 C and TZS1 44.9 C after 32 s |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## Every shape once, median of 12 passes

| Shape | 8 tokens, ms | 12 tokens, ms | 16 tokens, ms | Each token from 13 to 16, ms | Chip at 16 tokens, W |
|---|---|---|---|---|---|
| 2 rows, large | 177.4 | 212.5 | 262.8 | 12.6 | 26.0 |
| 1 row | 189.1 | 237.6 | 293.9 | 14.1 | 26.0 |
| 2 rows | 183.2 | 194.8 | 213.5 | 4.7 | 25.4 |
| 4 rows | 192.8 | 220.2 | 338.3 | 29.5 | 19.9 |
| 2 rows, 16 per thread | 182.8 | 260.8 | 472.6 | 52.9 | 19.8 |
| 4 rows, 16 per thread | 516.6 | 1021.4 | 1450.9 | 107.4 | 15.1 |
| 2 rows, large | 173.1 | 211.0 | 258.2 | 11.8 | 25.2 |

## What that means

- **Fastest with 16 tokens:** 2 rows, 213.5 ms. The limit is 215 ms, so it goes on to the four pairs.
- **What a further token costs with small groups,** from 1 and 2 rows: about 18.8 ms for fetching with 1 row, half of it with 2 rows, and -4.7 ms that more rows cannot save.
- By that, 4 rows would take -0.0 ms for each further token. Measured: 29.5 ms. Much more means that something else runs out, such as the registers.
