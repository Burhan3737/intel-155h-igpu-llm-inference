# Branches against the chain, each way alone in blocks, 2026-12-26 13:51 (UTC-0500)

Engine `llama.cpp-b13683-branches`, one RAM stick. Blocks: chain, branches, branches, chain, 20 prompts each, up to 256 tokens per answer, temperature 0, thinking off. Without pauses, after 8 minutes to get warm. At most 15 guesses per round, and only 7 if the others are worth less than 0.32 tokens. **A diagnosis: no speed from it is a result.**

**Limits of E145 for the speed** (at least +5% at the median over all blocks, and each pair above 0): **FAILED.**

## All blocks

| 20 prompts | Chain of 7 | Branches | Change, median of the prompts | 90% range |
|---|---|---|---|---|
| Tokens per second | 16.95 | 17.53 | +3.2% | +2.0% to +7.8% |
| The same without summaries | 20.99 | 22.29 | +5.4% | +3.0% to +10.1% |
| Usable tokens per round | 3.59 | 4.48 | +19.7% | +18.0% to +26.5% |
| ms per round | 215 | 243 | +15.6% | +14.5% to +16.1% |
| Passes with fast RAM | 100% | 100% | | |
| GB/s in the RAM | 28.6 | 25.3 | | |
| Chip, W | 18.5 | 20.2 | | |
| TZS1, °C | 51.6 | 52.1 | | |

Tokens per second, change by type, median: code +2.7%, factual +10.7%, summary -3.1%, creative +11.8%, reasoning -1.0%.

## First pair, chain then branches

| 20 prompts | Chain of 7 | Branches | Change, median of the prompts | 90% range |
|---|---|---|---|---|
| Tokens per second | 16.95 | 17.54 | +3.6% | +1.9% to +7.9% |
| The same without summaries | 20.99 | 22.30 | +5.2% | +2.8% to +10.6% |
| Usable tokens per round | 3.59 | 4.48 | +19.7% | +18.0% to +26.5% |
| ms per round | 215 | 243 | +15.7% | +14.2% to +16.1% |
| Passes with fast RAM | 100% | 100% | | |
| GB/s in the RAM | 28.6 | 25.2 | | |
| Chip, W | 18.4 | 20.2 | | |
| TZS1, °C | 50.9 | 51.7 | | |

Tokens per second, change by type, median: code +3.1%, factual +10.8%, summary -3.0%, creative +11.7%, reasoning -1.0%.

## Second pair, branches then chain

| 20 prompts | Chain of 7 | Branches | Change, median of the prompts | 90% range |
|---|---|---|---|---|
| Tokens per second | 16.95 | 17.52 | +3.2% | +2.0% to +7.7% |
| The same without summaries | 20.99 | 22.21 | +5.7% | +2.8% to +9.7% |
| Usable tokens per round | 3.59 | 4.48 | +19.7% | +18.0% to +26.5% |
| ms per round | 214 | 243 | +15.7% | +14.9% to +16.3% |
| Passes with fast RAM | 100% | 100% | | |
| GB/s in the RAM | 28.7 | 25.4 | | |
| Chip, W | 18.7 | 20.2 | | |
| TZS1, °C | 52.3 | 52.6 | | |

Tokens per second, change by type, median: code +2.3%, factual +10.6%, summary -3.1%, creative +11.9%, reasoning -1.0%.

- chain: block 4 against block 1, tokens per second: +0.1% (median)
- branches: block 3 against block 2, tokens per second: +0.1% (median)
- Second texts that differ from the first ones of the same way: none

| Prompt | Tokens/s, first pair: chain, branches | Second pair: chain, branches | Change over all blocks |
|---|---|---|---|
| code | 25.39, 28.03 | 25.69, 27.97 | +9.6% |
| factual | 15.26, 16.91 | 15.28, 16.92 | +10.8% |
| summary | 15.55, 11.59 | 15.51, 11.61 | -25.3% |
| creative | 12.15, 13.11 | 12.18, 13.12 | +7.8% |
| reasoning | 29.99, 31.83 | 29.91, 32.01 | +6.6% |
| code-2 | 30.28, 30.41 | 30.47, 30.58 | +0.4% |
| factual-2 | 14.10, 16.12 | 14.14, 16.15 | +14.3% |
| summary-2 | 17.38, 16.31 | 17.41, 16.33 | -6.2% |
| creative-2 | 12.19, 14.09 | 12.17, 14.12 | +15.8% |
| reasoning-2 | 29.33, 30.57 | 29.34, 30.61 | +4.3% |
| code-3 | 16.53, 16.85 | 16.49, 16.82 | +2.0% |
| factual-3 | 17.63, 18.17 | 17.59, 18.12 | +3.0% |
| summary-3 | 14.70, 15.01 | 14.68, 14.98 | +2.1% |
| creative-3 | 24.64, 25.27 | 24.65, 25.48 | +3.0% |
| reasoning-3 | 33.45, 31.34 | 33.42, 31.31 | -6.3% |
| code-4 | 24.35, 25.41 | 24.40, 25.04 | +3.5% |
| factual-4 | 14.39, 15.94 | 14.40, 15.91 | +10.6% |
| summary-4 | 15.41, 15.42 | 15.38, 15.37 | +0.0% |
| creative-4 | 14.52, 19.32 | 14.54, 19.39 | +33.2% |
| reasoning-4 | 30.54, 28.59 | 30.74, 28.75 | -6.4% |
