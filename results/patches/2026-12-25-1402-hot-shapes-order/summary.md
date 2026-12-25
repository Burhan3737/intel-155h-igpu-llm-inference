# passes.py hot-shapes-order

2026-12-25 14:07, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 14336 MiB | 175.0 ms | TZS0 73.9 C and TZS1 60.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## Ended early

**Reason:** block 0, 256 rows at once, 1 tokens: the log does not confirm GGML_VK_MMV_MAX_COLS=32

What is above was finished before. A part without all its runs says so.
