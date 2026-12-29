# Evaluation of the third start (E148)

29 December 2026. By the limits in [plan.md](plan.md), fixed before the first run. The figures of the harness are in [results.md](results.md).

**The state of the RAM differed between the runs of the default. The session is stable, and the official figure is 3.32x** in continuous writing: three rounds, 20 tuning prompts, answers of up to 256 tokens one after the other, thinking off, one laptop with one RAM stick. In whole answers, with the reading of the prompt, it is 3.19x. A round costs 1.10 normal tokens and brings 3.70.

| Run | Setup | tok/s | Slow time, minutes 10-31 | Chip, W | Notes |
|---|---|---|---|---|---|
| 1 | default | 5.10 | 40% (normal) | 17.2 | The first run after hours of rest. The fastest default, so the measure |
| 2 | P12 | 17.47 | 18% | 18.1 | |
| 3 | default | 4.49 | 65% (mixed) | 19.4 | Disturbed, see below |
| 4 | P12 | 17.55 | 18% | 18.2 | |
| 5 | default | 4.85 | 49% (normal) | 16.9 | |
| 6 | P12 | 17.52 | 18% | 18.2 | |
| 7 | default | 4.78 | 52% (normal) | 16.8 | |

| Round | Against the default before it | Prompts below 3x |
|---|---|---|
| 1 | 3.31x | 7 of 20 |
| 2 | 3.78x, too high because of run 3 | 3 of 20 |
| 3 | 3.51x | 4 of 20 |

**Spread of the default:** 13% (20% allowed), 7% without run 3.

**Ranges** (`speedup_range.py 20261229T092119Z --kind headline`): 3.03-4.09x for other prompts of the same types, 2.85-4.80x by the places of the sorted speedups. The second one has the lowest lower end, so it counts.

**By type of text:** code 4.70x, facts 3.04x, summaries 2.83x, creative 2.80x, school maths 5.77x. The 12 prompts with ordinary text get 2.86x, the 8 with code and maths 5.69x. 7 of 20 prompts are below 3x. **The median lies between two groups, so it depends on the mix of prompts.** This is the weakest point of the figure.

**Run 3 was disturbed.** From 05:33 to 06:09 (UTC-5), other programs used about 4% of the processor instead of 1%. The Windows task `ScheduledDefrag` started at 05:33. The most active other program of the whole session was `svchost.exe`, the host for Windows services. The log does not say what it did, so the link is likely, not proven. 5 of 27 answers count as disturbed, which is under the limit for a repeat (over 20%). The official figure does not use this run.

**Outside check:** somebody with no part in the runs calculated everything again from the raw answers. Same figures; tokens and times of all 620 requests agree with the engine's log; no cached tokens; same model file, context and settings on both sides; no loops or broken texts. The files of `server-default` are byte for byte those of the official download (compared again on 29 December).

**What the three rounds do not show:** the P12 setup wrote the same texts in all three, so they repeat the timing, not the luck with the guesses. Counting only the first answer to each prompt gives 3.17x (calculated afterwards, not the definition of the plan).

**What may be said:** "3x on these prompts", with the range and the single RAM stick. **Not:** "at least 3x", "3x reached", 3.51x or 3.78x as the result, or anything about single answers longer than 256 tokens, which were not timed.

**Reading back: passed.** 1 clearly wrong token in 28,154 (0.4 per 10,000, limit 1.0); the default has none in 9,006. The setup writes nearly the same texts in every session, so this is no independent repeat of the count of 28 December (1 in 27,898).

**The exam of 48 questions (E149, the same day): passed.** 0 of 46 counted questions wrong. So both quality checks are passed. What is missing for the target is the check on the held-out prompts ([plan](../final-check/plan.md)).

**Prediction against result:** official 3.4x (3.1-3.65), measured 3.32x. Rounds 3.55x (3.25-3.75), measured 3.31x, 3.78x and 3.51x. Default 4.8 tok/s at the median, measured 4.81. P12 17.4, measured 17.5. Slow time of the default 50%, measured 40 to 65%; of P12 20%, measured 18%.
