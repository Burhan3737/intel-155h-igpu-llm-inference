# Evaluation of the final check (E150)

30 December 2026. By the limits in [plan.md](plan.md), fixed before the first run. The figures of the harness are in [results.md](results.md), place and conditions in [places.md](places.md).

**The official figure is 3.11x** in continuous writing, on 20 prompts that no tuning run has used: three rounds, answers of up to 256 tokens one after the other, thinking off, one laptop with one RAM stick. In whole answers, with the reading of the prompt, it is 2.87x. On the 20 tuning prompts it was 3.32x (E148). **The figure for the end is 3.11x. Whole answers stay below 3x.**

**What was compared:** the same model file, `Qwen3.5-9B-Q4_K_M.gguf`, in the official llama.cpp b13683 with default settings (`server-default`) and in an own build of the same version (`server-p12-dflux-all`: changes P7, P9, P10, P12 and N10) with the helper DFlux by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University. No licence is stated for the weights of DFlux, so they are used for measurements only.

| Run | Setup | tok/s | Slow time, minutes 10-31 | Chip, W |
|---|---|---|---|---|
| 1 | default | 5.16 | 38% (normal) | 17.8 |
| 2 | P12 | 17.12 | 17% | 18.7 |
| 3 | default | 4.88 | 47% (normal) | 17.3 |
| 4 | P12 | 17.14 | 17% | 18.7 |
| 5 | default | 4.95 | 45% (normal) | 17.3 |
| 6 | P12 | 17.15 | 17% | 18.8 |
| 7 | default | 4.89 | 48% (normal) | 17.3 |

| Round | Against the default before it |
|---|---|
| 1 | 3.11x |
| 2 | 3.29x |
| 3 | 3.34x |

**The session is stable.** The default runs lie within 7% (20% allowed), the slowest P12 run is far above the fastest default, and 3 of 415 answers were disturbed. The first default run is the fastest, with the least slow time of the RAM, and it is the measure. Against the usual default it would be 3.31x, which is not the official figure.

**Ranges** (`speedup_range.py 20261230T092000Z --kind headline`): 2.90-3.82x for other prompts of the same types, 2.78-4.62x by the places of the sorted speedups. The second one has the lowest lower end, so it counts. **Both reach below 3x.**

**By type of text:** code 4.37x, facts 2.75x, summaries 2.95x, creative 2.80x, school maths 5.70x. The 12 prompts with ordinary text get 2.83x, the 8 with code and maths 5.39x. **9 of 20 prompts are below 3x.** The 5 own prompts get 2.73x, the 15 public ones 3.17x. As with the tuning prompts, the median lies between two groups, so it depends on the mix of prompts. The two speedups in the middle are 3.05x and 3.17x. When the prompts are drawn again within their types, about 16% of the draws give less than 3x (calculated by the outside check). This is the weakest point of the figure.

**What the three rounds do not show:** the P12 setup wrote identical texts in all three, so they repeat the timing, not the luck with the guesses. Counting only the first answer to each prompt gives 3.13x (calculated afterwards, not the definition of the plan).

**Timed before:** 13 setups with whole answers, 9 of them in continuous writing, all on the tuning prompts, and many more tests of single passes. This setup was chosen with them, and only this one was timed on these prompts.

**Over the faster of the two references:** the same 3.11x. `server-cpu` was slower than `server-default` in continuous writing (0.90x, E047), so by the rules it did not take part here.

**Outside check:** somebody with no part in the runs calculated everything again from the raw answers. Same figures; tokens and times of all 627 requests agree with the engine's log; no cached tokens; same model file, context, settings and order of prompts; no gaps, no loops; harness and plan unchanged since before the start. Not checked: whether the makers of DFlux trained with these public prompts.

**Reading back (30 December, 08:23 to 08:36): passed.** 2 clearly wrong tokens in 27,891 (0.7 per 10,000, limit 1.0); the default has none in 9,108. A setup without any fault would have at least as many in 57% of cases. The three runs of P12 hold the same texts, so this is close to one count of a third of these tokens. With the exam (E149), both quality checks are passed.

## Prediction against result

| | Prediction | Result |
|---|---|---|
| Official figure | 3.35x (2.85-3.9) | 3.11x, within the range |
| Usable tokens per round | 3.8 (3.3-4.3) | 3.68 |
| Default, median of its runs | 4.8 tok/s (4.5-5.15) | 4.92 |
| Ordinary text | 2.9x (2.6-3.2) | 2.83x |
| Code and school maths | 5.4x (4.6-6.0) | 5.39x |
| Default runs within 20% | 90% | 7% apart |

## What may be said

By the limits of the plan: **"3x on these prompts", with the range and the single RAM stick. The target is reached:** at least 3.00x on prompts that no tuning run has used, with the exam and the reading back passed. Not "at least 3x", because the range begins at 2.78x. Not 3.29x, 3.31x or 3.34x as the result. Nothing about single answers longer than 256 tokens, which were not timed. For ordinary text alone, it is 2.83x.
