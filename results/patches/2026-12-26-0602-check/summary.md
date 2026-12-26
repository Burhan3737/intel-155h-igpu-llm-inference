# passes.py check

2026-12-26 06:05, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## llama.cpp's own check of single GPU steps

| Steps | Switches | Result | Minutes |
|---|---|---|---|
| states | without | 106/106 passed | 0.2 |
| states | with | 106/106 passed | 0.2 |
| sizes | without | 18/18 passed | 0.3 |
| sizes | with | 18/18 passed | 0.3 |
| sizes-1 | without | 18/18 passed | 0.3 |
| sizes-1 | with | 18/18 passed | 0.3 |
| matrices | without | 540/540 passed | 0.4 |
| matrices | with | 540/540 passed | 0.4 |
| merged | without | 184/184 passed | 0.2 |
| merged | with | 184/184 passed | 0.3 |

Switches: `GGML_VK_RM_KQ=1 GGML_VK_MMV_LARGE_M=300000`.

Each of the real sizes ran in a program of its own, so that the guards around its tensors start with zeros instead of the rest of an earlier case. A NaN in a guard would mean no result.

**Passed:** exactly the same steps pass with the switches as without.
