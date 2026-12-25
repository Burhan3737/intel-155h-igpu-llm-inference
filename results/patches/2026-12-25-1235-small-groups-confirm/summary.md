# passes.py small-groups-confirm

2026-12-25 12:40, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 14336 MiB | 172.7 ms | TZS0 47.9 C and TZS1 44.9 C after 142 s |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## 2 rows, large up to 32 rows, against the confirmed shape

| Shape | 8 tokens, ms | 12 tokens, ms | 16 tokens, ms | Each token from 13 to 16, ms | Chip at 16 tokens, W |
|---|---|---|---|---|---|
| 2 rows, large | 174.7 | 210.3 | 258.8 | 12.1 | 24.8 |
| 2 rows, large up to 32 rows | 181.8 | 192.0 | 206.0 | 3.5 | 25.6 |
| 2 rows, large up to 32 rows | 181.4 | 191.8 | 210.7 | 4.7 | 25.1 |
| 2 rows, large | 173.6 | 211.8 | 259.1 | 11.8 | 25.0 |
| 2 rows, large | 173.6 | 211.7 | 258.7 | 11.8 | 25.4 |
| 2 rows, large up to 32 rows | 183.2 | 191.5 | 204.3 | 3.2 | 26.6 |
| 2 rows, large up to 32 rows | 181.7 | 191.9 | 210.6 | 4.7 | 25.4 |
| 2 rows, large | 173.5 | 210.4 | 259.9 | 12.4 | 25.6 |

## Verdict

- 16 tokens take 208.3 (204.3 to 210.7) ms, 51.1 (48.3 to 54.4) ms less than with the confirmed shape.
- **Passed.** Needed: a median of at most 215 ms, and faster in all 4 pairs.
