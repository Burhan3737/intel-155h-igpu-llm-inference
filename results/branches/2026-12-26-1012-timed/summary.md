# Branches against the chain, `timed`, 2026-12-26 10:12 (UTC-0500)

Engine `llama.cpp-b13683-branches`, one RAM stick. At most 15 guesses per round, and only 7 if the others are worth less than 0.32 tokens. 20 prompts, up to 256 tokens each, temperature 0, thinking off. Without pauses, after 5 minutes to get warm. **A diagnosis: no speed from it is a result.**

| Median of the prompts | Chain of 7 | Branches | Change, median of the prompts | 90% range |
|---|---|---|---|---|
| Usable tokens per round | 3.59 | 4.48 | +19.7% | +18.0% to +26.5% |
| Time per round, ms | 281 | 284 | +4.4% | +1.1% to +8.1% |
| Tokens per second | 15.63 | 16.43 | +15.7% | +10.2% to +20.0% |

Check: the chain has -0.1% usable tokens against the finished count of the same prompts, 3.59. That is within 2%, as it should be.
With branches, 89% of the rounds sent more than 7 guesses.

| Parts of a round, ms on average | guess | choose | pass | accept | store |
|---|---|---|---|---|---|
| chain | 48.3 | 0.1 | 202.8 | 14.8 | 1.2 |
| branches | 46.0 | 0.6 | 219.2 | 16.0 | 1.2 |

| During the answers, on average | GB/s in the RAM | Chip | Graphics unit | TZS1 |
|---|---|---|---|---|
| chain | 23.4 | 18.3 W | 1886 MHz | 62 °C |
| branches | 22.8 | 20.2 W | 1866 MHz | 62 °C |

The first answer of the chain, once more at the end: -28.6%. Less than 3% is noise.

| Prompt | Usable tokens: chain, branches | ms per round: chain, branches | Tokens/s: chain, branches | Change | Texts |
|---|---|---|---|---|---|
| code | 5.54, 6.89 | 214, 244 | 25.84, 28.28 | +9.5% | the same |
| factual | 3.22, 4.11 | 245, 240 | 13.00, 17.11 | +31.5% | part at token 183, scores 0.166 apart |
| summary | 3.43, 3.16 | 217, 261 | 15.65, 12.06 | -23.0% | part at token 48, scores 0.097 apart |
| creative | 2.52, 3.17 | 286, 251 | 8.84, 12.59 | +42.5% | part at token 219, scores 0.002 apart |
| reasoning | 6.54, 7.73 | 266, 269 | 24.60, 28.74 | +16.8% | part at token 30, scores 0.025 apart |
| code-2 | 6.68, 7.29 | 284, 285 | 23.07, 25.56 | +10.8% | part at token 164, scores 0.006 apart |
| factual-2 | 2.95, 3.91 | 288, 290 | 10.20, 13.37 | +31.0% | part at token 24, scores 0.021 apart |
| summary-2 | 3.86, 4.55 | 220, 271 | 17.59, 16.82 | -4.4% | part at token 100, scores 0.039 apart |
| creative-2 | 2.54, 3.40 | 277, 310 | 9.12, 10.97 | +20.4% | part at token 72, scores 0.035 apart |
| reasoning-2 | 6.38, 7.50 | 286, 283 | 22.26, 26.52 | +19.2% | the same |
| code-3 | 3.48, 4.10 | 294, 314 | 11.73, 12.92 | +10.2% | part at token 49, scores 0.110 apart |
| factual-3 | 3.70, 4.40 | 291, 302 | 12.69, 14.54 | +14.6% | part at token 182, scores 0.008 apart |
| summary-3 | 3.19, 4.03 | 254, 260 | 12.57, 15.41 | +22.6% | part at token 138, scores 0.040 apart |
| creative-3 | 5.24, 6.28 | 250, 245 | 20.96, 25.33 | +20.8% | part at token 98, scores 0.091 apart |
| reasoning-3 | 7.29, 7.50 | 298, 313 | 24.46, 23.98 | -2.0% | the same |
| code-4 | 5.20, 6.22 | 294, 317 | 17.66, 19.60 | +11.0% | part at token 176, scores 0.007 apart |
| factual-4 | 3.02, 3.86 | 293, 317 | 10.26, 12.19 | +18.9% | part at token 46, scores 0.086 apart |
| summary-4 | 3.41, 4.32 | 219, 269 | 15.60, 16.04 | +2.8% | part at token 57, scores 0.312 apart |
| creative-4 | 3.04, 4.72 | 279, 323 | 10.88, 14.62 | +34.4% | part at token 2, scores 0.106 apart |
| reasoning-4 | 6.71, 7.06 | 289, 296 | 23.21, 23.36 | +0.6% | the same |

Tokens per second, change by type, median: code +10.5%, factual +25.0%, summary -0.8%, creative +27.6%, reasoning +8.7%.
