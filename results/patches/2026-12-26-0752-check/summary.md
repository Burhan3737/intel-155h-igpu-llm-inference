# passes.py check

2026-12-26 07:52, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## llama.cpp's own check of single GPU steps

| Steps | Switches | Result | Minutes |
|---|---|---|---|
| states | without | 106/106 passed | 0.2 |
| states | with | 106/106 passed | 0.2 |

Switches: `GGML_VK_GDN_DIRECT_STATE=1`.

**Passed:** exactly the same steps pass with the switches as without.
