# The practical limit of the RAM

2026-12-24 11:38, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

| Threads | Processor alone | Beside the GPU: processor | GPU | Together | Of 41.6 | GPU clock |
|---|---|---|---|---|---|---|
| 2 | 30.8 | 12.2 | 16.0 | 28.3 | 68% | 1950 MHz |
| 4 | 33.7 | 14.2 | 14.4 | 28.5 | 69% | 1950 MHz |
| 6 | 32.0 | 14.8 | 13.8 | 28.6 | 69% | 1950 MHz |
| 8 | 32.9 | 14.8 | 13.7 | 28.5 | 69% | 1950 MHz |

All speeds in GB/s.

- **The processor alone:** at best 33.7, with 4 threads.
- **The GPU alone, writing without drafting:** 30.2 on average over a whole token (169 ms), small steps and waits included.
- **Both together:** at best 28.6, with 6 threads. Against the better one alone: -15%.
- **Identical repeats** differ by up to 7.5%. Up to 5% is allowed.
- **Start:** TZS0 49.9 C and TZS1 44.9 C. **Highest TZS1:** 46.9 °C with the processor alone, 51.9 °C together.

**At least 33.7 GB/s are possible.** This reader runs in Python and may stay below the real limit. So 36 GB/s or more is proof, but a lower value is not.

What follows from it: research\round-anatomy.md, section 6, test 1.
