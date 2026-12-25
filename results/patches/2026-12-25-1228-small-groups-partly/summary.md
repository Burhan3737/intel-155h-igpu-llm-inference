# passes.py small-groups-partly

2026-12-25 12:34, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 14336 MiB | 172.1 ms | TZS0 47.9 C and TZS1 44.9 C after 172 s |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## Large groups only for the small matrices, median of 12 passes

| Shape | 8 tokens, ms | 12 tokens, ms | 16 tokens, ms | Each token from 13 to 16, ms | Chip at 16 tokens, W |
|---|---|---|---|---|---|
| 2 rows | 182.2 | 193.7 | 214.4 | 5.2 | 24.9 |
| 2 rows, large up to 32 rows | 182.6 | 191.9 | 203.9 | 3.0 | 26.6 |
| 2 rows, large up to 1024 rows | 180.4 | 191.3 | 210.9 | 4.9 | 25.4 |
| 2 rows | 183.5 | 192.8 | 208.4 | 3.9 | 25.1 |
| 2 rows, large up to 4096 rows | 175.3 | 195.8 | 220.1 | 6.1 | 25.9 |
| 2 rows, large up to 1024 rows | 181.9 | 191.3 | 204.5 | 3.3 | 25.7 |
| 2 rows, large up to 32 rows | 182.9 | 191.2 | 210.1 | 4.7 | 25.4 |
| 2 rows | 183.1 | 193.6 | 222.5 | 7.2 | 24.7 |

## E121

- Small groups for everything: 215.1 (208.4 to 222.5) ms with 16 tokens
- 2 rows, large up to 32 rows: 207.0 (203.9 to 210.1) ms with 16 tokens, -8.1 ms against small groups for everything
- 2 rows, large up to 1024 rows: 207.7 (204.5 to 210.9) ms with 16 tokens, -7.4 ms against small groups for everything
- 2 rows, large up to 4096 rows: 220.1 ms with 16 tokens, +5.0 ms against small groups for everything
- **Used from now on: 2 rows, large up to 32 rows.** A mixture has to save at least 2 ms.
