# passes.py hot-shapes-shared

2026-12-26 07:49, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The engine

Build: `engines/llama.cpp-b13683-shared`, its ggml-vulkan.dll has the SHA-256 `bf7b45ace26eaac6`...

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 11946 MiB | 172.1 ms | TZS0 68.9 C and TZS1 59.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## The last 100 s of each block

| Block | Shape | Tokens | ms per pass | Median | GB of a pass | GB/s | Slow readings | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Clock, MHz | TZS1 | GB/s while slow |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warm-up | 2 rows, large | 8 | 245.6 | 262.7 | 5.76 | 23.4 | 69% | 20.6 | 12.7 | 1.7 | 5.05 | 3.12 | 1950 | 58 | 21.8 |
| 1 | 2 rows, large | 8 | 261.7 | 265.6 | 5.77 | 22.0 | 87% | 20.1 | 12.3 | 1.8 | 5.27 | 3.21 | 1950 | 59 | 21.8 |
| 2 | shared inputs | 8 | 231.8 | 229.6 | 5.82 | 25.1 | 30% | 17.2 | 9.3 | 1.7 | 3.98 | 2.16 | 1950 | 58 | 22.4 |
| 3 | shared inputs | 16 | 249.3 | 241.1 | 6.06 | 24.3 | 54% | 19.5 | 11.7 | 1.7 | 4.87 | 2.91 | 1950 | 58 | 21.6 |
| 4 | shared inputs | 8 | 237.0 | 238.4 | 5.82 | 24.6 | 31% | 17.1 | 9.2 | 1.7 | 4.05 | 2.19 | 1950 | 58 | 22.4 |
| 5 | 2 rows, large | 8 | 268.9 | 267.6 | 5.77 | 21.5 | 98% | 19.9 | 12.1 | 1.7 | 5.34 | 3.25 | 1950 | 59 | 21.6 |

Means, except for the column Median. GB/s: read and written together.

## Minute by minute

| Shape | Tokens | Minute 1 | Minute 2 | Minute 3 |
|---|---|---|---|---|
| 2 rows, large | 8 | 173.4 ms, 33.0 GB/s | 199.1 ms, 28.8 GB/s | 244.4 ms, 23.5 GB/s |
| 2 rows, large | 8 | 237.2 ms, 24.3 GB/s | 261.9 ms, 22.0 GB/s |  |
| shared inputs | 8 | 219.0 ms, 26.5 GB/s | 231.8 ms, 25.1 GB/s |  |
| shared inputs | 16 | 223.8 ms, 27.0 GB/s | 249.6 ms, 24.3 GB/s |  |
| shared inputs | 8 | 227.1 ms, 25.6 GB/s | 236.8 ms, 24.6 GB/s |  |
| 2 rows, large | 8 | 245.9 ms, 23.5 GB/s | 269.0 ms, 21.5 GB/s |  |

## E128: shared inputs on the hot laptop

- **8 tokens: passed.** Shared inputs take 11.4 and 11.8% less time than the confirmed shape in the two pairs of blocks, on average 234.4 instead of 265.3 ms. Needed: at least 5% in both. Expected: 13% (5 to 18).
- **More tokens: passed.** A pass of 16 tokens takes 249.3 ms. Against 8 tokens with the faster of the two shapes, each token above 8 costs 1.86 ms. Allowed: 2.8 ms. Expected: 2.5 ms (1.5 to 5).
- **The RAM:** 24.8 instead of 21.8 GB/s with 8 tokens, and 24.3 with 16. While it is slow, it lets 22.4 instead of 21.7 GB/s through, and 21.6 with 16. A pass moves 5.82 instead of 5.77 GB, and 6.06 with 16. The chip draws 17.1 instead of 20.0 W, and 19.5 with 16.
- **Was the laptop hot? Yes.** With the confirmed shape, the RAM delivered 22.0 and 21.5 GB/s. Below 26 in both blocks counts as hot. 93% of the readings were slow.
- **Not in these passes:** scoring more than one token, and the processor's part of N10, about 0.7 ms for each token above 8 (calculated).
