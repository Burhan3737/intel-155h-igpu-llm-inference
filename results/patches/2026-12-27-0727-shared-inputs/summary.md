# passes.py shared-inputs

2026-12-27 07:34, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The engine

Build: `engines/llama.cpp-b13683-shared`, its ggml-vulkan.dll has the SHA-256 `bf7b45ace26eaac6`...

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 8004 MiB | 172.8 ms | TZS0 45.9 C and TZS1 44.9 C after 91 s |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## Medians of 12 passes

| Tokens | Today's best shape, ms | Shared inputs, ms | Difference in the same round, ms |
|---|---|---|---|
| 2 | 162.2 (162.0 to 162.5) | 165.7 (165.4 to 165.7) | 3.3 (3.2 to 3.7) |
| 4 | 165.3 (165.1 to 165.5) | 170.4 (169.6 to 171.3) | 5.1 (4.4 to 5.9) |
| 5 | 167.0 (166.3 to 168.3) | 173.6 (173.1 to 180.2) | 6.4 (5.4 to 13.4) |
| 6 | 168.2 (167.8 to 168.8) | 173.8 (173.5 to 174.7) | 5.6 (4.9 to 6.9) |
| 8 | 174.4 (173.1 to 174.5) | 177.4 (176.8 to 177.9) | 3.2 (2.3 to 4.5) |
| 9 | 182.7 (181.8 to 184.2) | 177.5 (177.3 to 177.6) | -5.3 (-6.7 to -4.1) |
| 12 | 190.2 (190.0 to 190.3) | 182.2 (181.5 to 182.9) | -8.0 (-8.6 to -7.4) |
| 16 | 206.8 (203.1 to 209.6) | 201.6 (200.6 to 202.4) | -5.1 (-8.9 to -0.9) |

Medians of 4 rounds, in brackets the lowest and the highest. Today's best shape: P7 for up to 8 tokens, small groups for more.

- **Each token above 8 costs 3.49 (3.27 to 3.50) ms,** from 16 tokens with shared inputs against 8 with the faster one. So far: 4.3 ms (E120).
- **For short answers: `GGML_VK_MMVQ_SHARED_FROM=9`.** From there on, shared inputs take no longer at any of these sizes.
