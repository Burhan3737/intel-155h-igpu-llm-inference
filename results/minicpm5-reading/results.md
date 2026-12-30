# MiniCPM5's slow start: the cause is found (E151)

29 December 2026, 12:04 to 12:12. [Plan and prediction](plan.md), script `run.py`, raw figures `runs.jsonl`. Official Vulkan download b13683, `GGML_VK_DISABLE_FUSION=1`, one RAM stick, no cooling before it. A diagnosis, no speedup of the 9B.

| Tokens per pass, at most | 42 tokens | 104 tokens | 900 tokens (one run) |
|---|---|---|---|
| 512 (default) | 5.65 s | 6.67 s | 30.5 s |
| 64 | 5.92 s | 12.83 s | 90.7 s |
| 24 | 2.77 s | 7.47 s | - |
| **20** | **1.33 s** | **3.24 s** | 28.4 s |
| 16 | 1.38 s | 3.29 s | 29.0 s |
| 8 | 1.22 s | 2.97 s | - |

- **The cause:** above 20 tokens in one pass, llama.cpp changes to a method for large batches, which is slow for this model on this graphics unit. MiniCPM5 uses 16 of 160 experts per token, and the direct way is allowed only while tokens times 16 is at most twice the number of experts. The jump lies exactly there, between 20 and 24.
- **The way around it:** `-ub 20`. Short questions are read 4.2 and 2.1 times as fast. The 900 tokens took no longer, but that is one run, and a difference of 7% shows nothing.
- **Prediction:** all six figures lie within their ranges, and the jump came between 20 and 24 as expected.
- **Limit met:** both short lengths at least twice as fast. 104 tokens met it narrowly (2.06 times).
- **On the 48 questions (E152, [plan](plan-2.md), [figures](../assistant/2026-12-30-0226/summary.md)):** all 48 right, 7.4 right answers per minute instead of 4.5, against 7.2 for the 9B with DFlux. 1.03x (90% range 0.88-1.19) is a tie, and 1.2x was needed.
- **Not shown:** which part of the slow method costs the time, whether other models with experts have the same jump, and whether any answer changes.
