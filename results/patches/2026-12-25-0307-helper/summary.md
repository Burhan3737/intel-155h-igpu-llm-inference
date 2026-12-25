# passes.py helper

2026-12-25 03:08, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The helpers' matrices with 8 tokens, each size on its own

| Matrix, rows x columns | In a guess of our DFlash, DFlux | Control, ms | Change, ms |
|---|---|---|---|
| q4_0_1024x4096 | 12, 20 times | 0.05 | +0.00 |
| q4_0_4096x4096 | 12, 10 times | 0.32 | -0.03 |
| q4_0_4096x12288 | 6, 5 times | 0.99 | -0.15 |
| q4_0_12288x4096 | 12, 10 times | 0.90 | -0.04 |
| q4_0_4096x32768 | 1, 0 times | 3.16 | -0.88 |
| q4_0_4096x20480 | 0, 1 times | 1.81 | -0.39 |
| q4_0_16384x4096 | 6, 6 times | 1.22 | -0.02 |
| our DFlash | **all of them together, calculated** | 31.82 | -2.72 |
| DFlux | **all of them together, calculated** | 27.48 | -1.91 |

TZS1: 57.9, 58.9, 58.9, 58.9, 58.9 °C.

Switches: `GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288`.

**Harmless.** A guess takes -2.7 ms with our DFlash and -1.9 ms with DFlux. Allowed: at most 1 ms more.
