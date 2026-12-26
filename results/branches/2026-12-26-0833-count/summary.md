# Branches against the chain, `count`, 2026-12-26 08:33 (UTC-0500)

Engine `llama.cpp-b13683-branches`, one RAM stick. At most 15 guesses per round, and only 7 if the others are worth less than 0.32 tokens. 20 prompts, up to 256 tokens each, temperature 0, thinking off. **A diagnosis: no speed from it is a result.**

| Median of the prompts | Chain of 7 | Branches | Change, median of the prompts | 90% range |
|---|---|---|---|---|
| Usable tokens per round | 3.59 | 4.48 | +19.7% | +18.0% to +26.5% |

Check: the chain has -0.1% usable tokens against the finished count of the same prompts, 3.59. That is within 2%, as it should be.
With branches, 89% of the rounds sent more than 7 guesses.

| Prompt | Usable tokens: chain, branches | Texts |
|---|---|---|
| code | 5.54, 6.89 | the same |
| factual | 3.22, 4.11 | part at token 183, scores 0.166 apart |
| summary | 3.43, 3.16 | part at token 48, scores 0.097 apart |
| creative | 2.52, 3.17 | part at token 219, scores 0.002 apart |
| reasoning | 6.54, 7.73 | part at token 30, scores 0.025 apart |
| code-2 | 6.68, 7.29 | part at token 164, scores 0.006 apart |
| factual-2 | 2.95, 3.91 | part at token 24, scores 0.021 apart |
| summary-2 | 3.86, 4.55 | part at token 100, scores 0.039 apart |
| creative-2 | 2.54, 3.40 | part at token 72, scores 0.035 apart |
| reasoning-2 | 6.38, 7.50 | the same |
| code-3 | 3.48, 4.10 | part at token 49, scores 0.110 apart |
| factual-3 | 3.70, 4.40 | part at token 182, scores 0.008 apart |
| summary-3 | 3.19, 4.03 | part at token 138, scores 0.040 apart |
| creative-3 | 5.24, 6.28 | part at token 98, scores 0.091 apart |
| reasoning-3 | 7.29, 7.50 | the same |
| code-4 | 5.20, 6.22 | part at token 176, scores 0.007 apart |
| factual-4 | 3.02, 3.86 | part at token 46, scores 0.086 apart |
| summary-4 | 3.41, 4.32 | part at token 57, scores 0.312 apart |
| creative-4 | 3.04, 4.72 | part at token 2, scores 0.106 apart |
| reasoning-4 | 6.71, 7.06 | the same |

Usable tokens per round, change by type, median: code +18.6%, factual +27.8%, summary +22.2%, creative +29.8%, reasoning +11.4%.
