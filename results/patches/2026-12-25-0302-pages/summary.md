# passes.py pages

2026-12-25 03:04, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## Does filling the RAM once help?

| Load | Free RAM before, MiB | Memory handed out after, s | Pass of 4 tokens, ms | Fastest, ms | TZS1 |
|---|---|---|---|---|---|
| before-1 | 19256 | 0.47 | 183.5 | 173.7 | 51.9 |
| before-2 | 19216 | 0.52 | 181.5 | 172.2 | 52.9 |
| before-3 | 19206 | 0.54 | 182.4 | 173.8 | 53.9 |
| filled-1 | 19850 | 0.71 | 175.1 | 171.6 | 54.9 |
| filled-2 | 19816 | 0.48 | 174.1 | 169.8 | 55.9 |
| filled-3 | 19810 | 0.47 | 174.3 | 172.0 | 55.9 |

Before filled-1: filled 14.0 GiB in 5.0 s.

Start: TZS0 53.9 C and TZS1 51.9 C, still warm.

**It helps:** 182.4 ms before, 174.3 ms after. Normal: at most 176 ms, and the memory handed out within 0.45 s.
