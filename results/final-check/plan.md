# The final check on prompts that no test has used

Written on 29 December 2026, before any run with a held-out prompt and a helper. The results will be in `results.md`, beside this file.

**Question:** does the own engine with all changes (set P12, with the helper DFlux) write at least 3x as fast as `server-default` in continuous writing, on 20 prompts that no tuning run has used?

**Why:** on the 20 tuning prompts, it is 3.32x over three rounds ([evaluation](../confirm-own-builds-3/evaluation.md), E148). Every choice so far was made with these prompts, so the figure may flatter it. By the [rules](../../experiments/RULES.md#before-presenting-any-result), the figure for the end is the one from the held-out prompts, whatever it is.

**Every speed comes from a laptop with one RAM stick,** with thinking off, temperature 0 and answers of up to 256 tokens, one after the other.

## Before the first run

- **The exam of 48 questions (E149) has to be passed.** If it is failed, this check does not take place with this setup.
- **A second held-out set is drawn** ([second-prompt-set.md](../../research/second-prompt-set.md)), because every later change needs prompts that nobody has seen.
- Nothing in `bench\`, the engine folders, the entries of the two setups or the prompts changes from the exam to the end of this check.
- Place, conditions and stop rules as in the [plan of E148](../confirm-own-builds-3/plan.md#before-the-start): one place, a hard surface, nobody uses the laptop, battery full, no other scan. A night suits best: 4 hours 20 minutes, not between 03:30 and 04:20.

## Order

default, P12, default, P12, default, P12, default. Three rounds, 37.5 minutes per run at most. The last default is added by the script.

```powershell
python -B results\phase-1\session.py --folder results\final-check --list
python -I -B research\ram_clock.py log results\final-check\ram-1.csv.gz
python -B bench\watched_run.py results\final-check\others-1.csv python -B results\phase-1\session.py --folder results\final-check final
python -I -B research\ram_clock.py stop
```

**If it is interrupted,** the block begins afresh from its first run, with the same prompts. The figures of the interrupted runs are named, never used. No setting changes in between.

**Nobody opens the prompts or the answers.** The scripts show only speeds and counts. The evaluation is checked by somebody who had no part in the runs.

## Limits

Those of [E148](../confirm-own-builds-3/plan.md#limits): three rounds; the slowest run of the P12 setup above the fastest default; default runs more than 20% apart mean unstable, repeat. Each round is reported with the share of slow time.

| Official figure | What it is called |
|---|---|
| At least 3.00x, and the whole range above it | "At least 3x" |
| At least 3.00x | "3x on these prompts", with the range. **The target is reached,** with the exam and the reading back passed |
| Below 3.00x | The figure with two decimals. The target is missed, and work continues |

The figure is published together with the one from the tuning prompts, the figures of every type of text, and the number of setups that were timed before. The texts are read back afterwards (`read_back.py count --final`), with the usual limit.

## Prediction

| | Prediction |
|---|---|
| Official figure | **3.35x (2.85-3.9),** 80% for at least 3.00x |
| Usable tokens per round, median | 3.8 (3.3-4.3) |
| `server-default`, median of its runs | 4.8 tok/s (4.5-5.15) |
| Ordinary text (12 prompts) | 2.9x (2.6-3.2) |
| Code and school maths (8 prompts) | 5.4x (4.6-6.0) |
| The default runs stay within 20% | 90% |

**Basis:** 3.32x on the tuning prompts, with 3.70 usable tokens per round. On 100 other prompts, the same helper got 3.89 instead of 3.62 (E112), so the tuning prompts are not too easy. The range is wide because the median of 20 prompts falls between two groups of texts, and a single prompt can move it.
