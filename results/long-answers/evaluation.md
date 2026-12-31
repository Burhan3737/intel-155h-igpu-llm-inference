# Evaluation: answers of up to 1,024 tokens (E153)

31 December 2026. By the limits in [plan.md](plan.md), fixed before the first run. The figures of the harness are in [results.md](results.md), place and conditions in [places.md](places.md).

**With answers of up to 1,024 tokens, the own engine writes 3.54x as fast as `server-default`: one round, indicative only.** Median of the 20 tuning prompts, continuous writing, thinking off, one laptop with one RAM stick. In whole answers, with the reading of the prompt, it is 3.33x. **The official figure stays 3.11x** (E150: three rounds, prompts that no tuning run has used, up to 256 tokens).

**What this shows: no difference to shorter answers.** One round can only show differences of 10%, so it shows neither that the lead shrinks nor that it grows, see below.

| Run | Setup | tok/s | Slow time, minutes 10-31 | Chip, W |
|---|---|---|---|---|
| 1 | default | 5.24 | 36% | 17.8 |
| 2 | P12 | 18.49 | 17% | 18.9 |
| 3 | default | 4.76 | 51% | 17.3 |

"Slow time" is the share of the time in which the RAM was slow. The border is 26.0 GB/s for the default and 24.5 for P12, so the shares of the two setups are not strictly comparable.

The default runs are 10% apart (20% allowed), so the session is stable. The faster one is the measure. Against the later one, the figure would be 3.78x.

**Ranges for other prompts:** 2.87-4.34x (prompts drawn again), 2.80-4.83x (places of the sorted speedups). Both begin below 3x. They do not cover the differences between rounds, because there is only one.

**By type of text:** code 4.79x, facts 2.86x, summaries 2.75x, creative 2.71x, school maths 5.74x. Ordinary text 2.81x, code and maths 5.33x. 8 of 20 prompts are below 3x.

## Why 3.54x is not a gain over the 3.32x of E148

On average, almost nothing changed against the same prompts with 256 tokens (E148, another day): 1.2% less at the median, 7 of 20 higher and 13 lower. Single prompts moved by up to 17% either way, mostly along with the usable tokens per round. The median of the 20 speedups rose all the same, because it lies between two groups of texts, ordinary text at about 2.8x and code and maths at about 5.3x. The two prompts in the middle went from 3.22x and 3.42x to 3.43x and 3.65x. **The same weakness holds for every median of this project.**

## Does an answer get slower towards its end?

| | Last quarter against the first, median of the prompts |
|---|---|
| Default, runs 1 and 3 | 3% slower in both |
| P12 setup | No clear change: 1% slower with the mean of each prompt's answers, 1% faster with their median |

By type, for the P12 setup (with the mean): summaries 9% slower, creative 2%, facts 1%, code 2% faster, maths 9% faster. The six prompts whose answers had more than 800 tokens got 2.67, 2.80, 2.92, 3.08, 3.65 and 5.68x.

## What this does not show

- **Answers of 1,000 tokens and more as a rule.** Answers ended where the model ended them: 508.5 tokens at the median with the default and 475.5 with P12. 4 of the 20 reached the limit with the default, 2 with P12. These numbers count the first answer to each prompt. Of all answers, 10 of 47 (default) and 11 of 82 (P12) reached it.
- **New prompts.** These are the 20 tuning prompts.
- **A confirmed figure.** One round can only show differences of 10%.

## Checks

- **Above 3.5x, an error is suspected first.** Calculated again from the tokens and the clock of the test script instead of the engine's own figures: 3.54x. Same model file, context and order of prompts on both sides, no cached tokens, no pause above 0.012 s. The memory was normal in all three runs; before run 1, the first probe was too slow (183.0 ms, limit 176) and the second fine (172.6), which the harness allows.
- **Independent check, by an AI agent that had no part in the runs: the figure holds.** From the raw records, with its own script: 3.54x and 3.33x. All 217 requests match the log of the engine, and no answer has loops that would help the guessing. The median is fragile: without any one prompt, it is 3.43x or 3.65x. The check corrected several sentences here that claimed too much.
- 2 of the 20 first answers have exactly the text of the default. Different wording alone says nothing about quality.
- **Reading back (07:05 to 07:24): passed.** 1 clearly wrong token in 48,977 (0.2 per 10,000, limit 1.0); the default has none in 16,200 (run 1 only; the first answers of run 3 have the same texts). The count for P12 includes the warm-up and some texts more than once: about 43,600 tokens are in different texts.

## Prediction against result

| | Prediction | Result |
|---|---|---|
| Speedup | 3.2x (2.85-3.55) | 3.54x, at the upper end of the range |
| Default, median of its two runs | 4.8 tok/s (4.4-5.1) | 5.00 |
| P12 setup | 16.8 tok/s (15-18) | 18.49, above the range. The median moved between the groups, as above |
| Default runs within 20% | 93% | 10% apart |
| P12, last quarter against the first | 4% slower (12% slower to 3% faster) | No clear change, 1% slower or faster by the method |

## What may be said

By the limits of the plan: **"about 3x also with answers of up to 1,024 tokens, on the tuning prompts, one round, indicative only",** and not shown to differ from shorter answers (2.99x to 3.65x). Not "longer answers gain more", and not 3.54x as the result of the project.

DFlux was made by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University. No licence is stated for its weights, so they are used for measurements only.
