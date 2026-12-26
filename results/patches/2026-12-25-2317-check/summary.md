# passes.py check

2026-12-25 23:21, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## llama.cpp's own check of single GPU steps

| Steps | Switches | Result | Minutes |
|---|---|---|---|
| states | without | 106/106 passed | 0.2 |
| states | with | 106/106 passed | 0.2 |
| sizes | without | 12/18 passed | 0.2 |
| sizes | with | 11/18 passed | 0.2 |
| matrices | without | 540/540 passed | 0.7 |
| matrices | with | 540/540 passed | 1.0 |
| merged | without | 184/184 passed | 0.6 |
| merged | with | 184/184 passed | 1.0 |

Switches: `GGML_VK_GDN_DIRECT_STATE=1 GGML_VK_MMV_MAX_COLS=32 GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288`.

**Not passed:** the results change with the switches.
