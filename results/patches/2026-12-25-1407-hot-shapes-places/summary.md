# passes.py hot-shapes-places

2026-12-25 14:08, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 14336 MiB | 174.2 ms | TZS0 68.9 C and TZS1 57.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## E123: where the intermediate results lie

| Shape | Tokens | Places planned for | Buffer, MiB | ms per pass, median |
|---|---|---|---|---|
| 2 rows, large | 8 | 512 | 485.30 | 175.0 |
| 2 rows, large | 8 | 16 | 15.41 | 173.6 |
| 2 rows, large | 8 | 16 | 15.41 | 175.4 |
| 2 rows, large | 8 | 512 | 485.30 | 174.5 |
| 2 rows, large up to 32 rows | 16 | 512 | 493.00 | 212.9 |
| 2 rows, large up to 32 rows | 16 | 16 | 15.41 | 217.7 |
| 2 rows, large up to 32 rows | 16 | 16 | 15.41 | 211.0 |
| 2 rows, large up to 32 rows | 16 | 512 | 493.00 | 217.6 |

- **8 tokens: not passed.** With places for 16 tokens, a pass is 0.1% shorter than with places for 512.
- **16 tokens: not passed.** With places for 16 tokens, a pass is 0.4% shorter than with places for 512.
- Needed: at least 2% shorter, and both tests with places for 16 tokens faster than both with 512.
