# Longer answers (E153)

Written on 31 December 2026, before any run of this test. The results will be in `results.md`, beside this file.

**Question:** does the own engine with all changes (set P12, with the helper DFlux) keep its lead over `server-default` if answers may be up to 1,024 tokens long instead of 256?

**Why:** the figure of 3.11x ([final check](../final-check/evaluation.md), E150) holds for answers of up to 256 tokens, and nothing longer was timed. It is the variation that the [rules](../../experiments/RULES.md#before-presenting-any-result) plan for the finished winner: one change, one round plus one more baseline run, **"one round, indicative only".**

**Every speed comes from a laptop with one RAM stick,** with thinking off and temperature 0, on the 20 tuning prompts. The held-out prompts are not used.

## What changes

Only the limit for an answer: 1,024 instead of 256 tokens, and with it the measured time, 45 instead of 25 minutes. Answers still end where the model ends them. With DFlux in the official engine (E129), the 20 answers had 413.5 tokens at the median, 17 of them more than 256, and 3 would reach 1,024. **So this tests answers of natural length, and only a few of 1,000 tokens.**

**Why 45 minutes for both sides:** `server-default` needs about 38 to 42 minutes for the 20 answers (10,510 tokens at 4.2 to 4.6 tok/s, calculated). A faster side that stopped earlier would be measured on a cooler laptop. The entry is the variation `long20` in `bench\config.toml`. The older one, `long`, uses only five prompts with pauses.

## Order

`server-default+long20`, `server-p12-dflux-all+long20`, `server-default+long20`. About 58 minutes per run, 3 hours in all. The texts are read back afterwards (`read_back.py count`).

The setup passed the ten questions, the exam (E149) and the reading back of its shorter texts (E150) with the same files.

```powershell
python -B results\phase-1\session.py --folder results\long-answers --list
python -I -B research\ram_clock.py log results\long-answers\ram-1.csv.gz
python -B bench\watched_run.py results\long-answers\others-1.csv python -B results\phase-1\session.py --folder results\long-answers long
python -I -B research\ram_clock.py stop
```

Conditions and stop rules are those of [E148](../confirm-own-builds-3/plan.md#before-the-start).

## Prediction

| | Prediction |
|---|---|
| Speedup, median of the 20 prompts, against the faster default run | **3.2x (2.85-3.55),** 78% for at least 3.00x |
| `server-default`, median of its two runs | 4.8 tok/s (4.4-5.1) |
| P12 setup | 16.8 tok/s (15-18) |
| The two default runs stay within 20% | 93% |
| P12 setup, last quarter of an answer against its first, median of the prompts | 4% slower (12% slower to 3% faster) |
| Reading back passes | 88% |

**Basis:** 3.32x on the same prompts with up to 256 tokens (E148). Slightly less is expected, because most of the added text is in the longest answers, and those are the prompts about facts, where the helper guesses less well.

## Limits

One round can only show a difference of 10%. The yardstick is E148's 3.32x, which comes from another day.

| Result | What it means |
|---|---|
| At least 3.00x | "About 3x also with answers of up to 1,024 tokens, on the tuning prompts, one round, indicative only" |
| 2.99x to 3.65x | Not shown to differ from shorter answers |
| Below 2.99x | Longer answers gain less. This is then said wherever the 3.11x is given |
| Default runs more than 20% apart | Unstable: repeat, no figure |

**The official figure stays 3.11x, whatever comes out here.** Above 3.65x, look for an error first.

DFlux was made by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University. Its weights state no licence, so they are used for measurements only.
