# passes.py hot-shapes-threads

2026-12-26 10:44, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The engine

Build: `engines/llama.cpp-b13683-shared`, its ggml-vulkan.dll has the SHA-256 `bf7b45ace26eaac6`...

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 12269 MiB | 173.2 ms | TZS0 72.9 C and TZS1 62.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## Ended early

**Reason:** its 13 minutes were over

What is above was finished before. A part without all its runs says so.
