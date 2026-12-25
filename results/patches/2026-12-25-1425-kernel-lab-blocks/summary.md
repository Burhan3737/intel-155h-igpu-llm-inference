# passes.py kernel-lab-blocks

2026-12-25 14:38, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## Blocks

| Block | Program | Six steps, ms | GB/s | GB/s while slow | Chip, W | TZS1 | Every 20 s, ms |
|---|---|---|---|---|---|---|---|
| warm-up | 2 rows, large groups, 8 tokens | 5.12 | 25.5 | 22.9 | 25.0 | 62 | 3.78, 3.74, 3.77, 3.84, 3.78, 3.77, 4.02, 4.81, 4.99, 5.18, 5.23, 5.36 |
| 1 | shared inputs, broadcast, 32 threads, 8 tokens | 4.48 | 28.9 | 24.4 | 21.9 | 63 | 4.44, 4.49, 4.47, 4.54, 4.45, 4.45, 4.48 |
| 2 | 2 rows, large groups, 8 tokens | 5.62 | 23.1 | 22.9 | 24.2 | 63 | 5.53, 5.48, 5.56, 5.61, 5.64, 5.68, 5.69 |
| 3 | shared inputs, broadcast, 32 threads, 8 tokens | 4.72 | 27.4 | 24.4 | 21.7 | 63 | 4.77, 4.80, 4.76, 4.72, 4.71, 4.68, 4.67 |
| 4 | 2 rows, large groups, 8 tokens | 5.66 | 22.9 | 22.9 | 24.2 | 63 | 5.61, 5.63, 5.66, 5.66, 5.65, 5.67, 5.68 |

Means over the last 50 slices of a block, about 100 s. GB/s: everything that the RAM reads and writes, by its counters.

## The verdict

- **Passed.** The new program takes 16.4 and 16.3% less time than the confirmed shape in the blocks beside it. Needed: at least 5% in both.
