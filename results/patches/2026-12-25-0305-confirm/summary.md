# passes.py confirm

2026-12-25 03:07, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## Patch 0002 again: GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288

| Run | 1 token, ms | against control | 8 tokens, ms | against control | TZS1 |
|---|---|---|---|---|---|
| control | 171.3 | +1.5% | 194.4 | -0.2% | 54.9 |
| GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288 | 170.6 | +0.4% | 179.9 | -7.5% | 54.9 |
| control | 168.7 | -0.8% | 194.7 | +0.5% | 55.9 |
| GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288 | 171.3 | +1.5% | 177.6 | -8.4% | 55.9 |
| control | 168.9 | -0.5% | 193.2 | -0.3% | 55.9 |
| GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288 | 168.2 | -0.9% | 176.6 | -8.5% | 56.9 |
| control | 170.8 | +1.5% | 192.8 | -0.7% | 56.9 |
| GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288 | 169.1 | -0.1% | 177.9 | -8.3% | 57.9 |
| control | 167.7 | -1.8% | 195.1 | +1.2% | 57.9 |

Control rows show how much two identical runs differ. A variant counts only if it differs by clearly more.

**Passed.** A pass of 8 tokens takes -15.8 ms (-8.2%) on average, and it is shorter in 4 of 4 pairs. Needed: at least 3% less, and shorter in every pair.
