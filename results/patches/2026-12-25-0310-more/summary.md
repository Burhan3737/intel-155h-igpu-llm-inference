# passes.py more

2026-12-25 03:12, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## Patch 0002: further shapes

| Run | 8 tokens, ms | Against the shape chosen last | TZS1 |
|---|---|---|---|
| the shape chosen last | 178.6 |  | 60.9 |
| 4 rows | 181.1 | +1.2% | 60.9 |
| 16 per thread | 203.7 | +13.9% | 61.9 |
| the shape chosen last | 179.3 |  | 60.9 |
| 4 rows, 16 per thread | 224.1 | +25.7% | 60.9 |
| the shape chosen last | 177.3 |  | 60.9 |
| 4 rows | 179.7 | +0.7% | 60.9 |
| 16 per thread | 202.0 | +13.2% | 60.9 |
| the shape chosen last | 179.7 |  | 60.9 |
| 4 rows, 16 per thread | 221.8 | +23.8% | 60.9 |
| the shape chosen last | 178.6 |  | 60.9 |

Chosen last: `GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288`.

**4 rows is the fastest of them, +0.9%.** That is not enough, so the shape chosen last stays. Needed: at least 1.5% less, and shorter in both pairs.
