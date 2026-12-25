# passes.py break

2026-12-24 21:26, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## Start

TZS0 58.9 C and TZS1 56.9 C, still warm.

## Patch 0002: shapes of the few-token programs

| Run | 1 token, ms | against control | 8 tokens, ms | against control | TZS1 |
|---|---|---|---|---|---|
| official DLL | 176.7 | -1.1% | 202.7 | +0.3% | 56.9 |
| control | 178.6 | +1.9% | 202.1 | +1.7% | 57.9 |
| 2 rows; 1 token: large groups up to 12288 rows | 177.3 | +0.2% | 204.1 | +1.8% | 58.9 |
| 4 rows; 1 token: 4 rows | 178.6 | +0.9% | 198.3 | -1.0% | 59.9 |
| control | 175.4 | +0.9% | 198.7 | +0.1% | 59.9 |
| 16 per thread; 1 token: 1 row | 173.7 | +0.9% | 194.4 | -1.2% | 60.9 |
| 2 rows, 16 per thread; 1 token: large groups everywhere | 175.6 | +2.0% | 188.9 | -4.0% | 60.9 |
| control | 169.0 | -1.7% | 194.8 | -0.5% | 60.9 |
| large groups up to 32 rows | 173.9 | +3.1% | 191.2 | -1.3% | 60.9 |
| large groups up to 12288 rows | 168.5 | -0.1% | 249.5 | +28.8% | 60.9 |
| control | 168.5 | +0.0% | 192.8 | -0.4% | 60.9 |
| 2 rows, large groups up to 12288 rows | 167.6 | -0.4% | 176.6 | -8.3% | 60.9 |
| control | 167.9 | -0.3% | 192.4 | -0.2% | 60.9 |

Control rows show how much two identical runs differ. A variant counts only if it differs by clearly more.

- **The official build against ours without switches:** -1.1% with 1 token, +0.3% with 8. Up to 3% is allowed.
- **Fastest with 8 tokens:** 2 rows, large groups up to 12288 rows, -8.3%, `GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288`.
- **Fastest with 1 token:** 2 rows; 1 token: large groups up to 12288 rows, +0.2%, `GGML_VK_MMV_LARGE_M=12288`.
- **Gets the second test:** `GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288`.

## Patch 0003: the state goes straight into the cache

| Run | 1 token, ms | against control | 8 tokens, ms | against control | TZS1 |
|---|---|---|---|---|---|
| control | 168.3 |  | 194.3 |  | 60.9 |

Control rows show how much two identical runs differ. A variant counts only if it differs by clearly more.

**Only 1 of 9 runs.**

**No verdict,** because runs are missing or failed.

## Ended early

**Reason:** somebody asked for it

What is above was finished before. A part without all its runs says so.
