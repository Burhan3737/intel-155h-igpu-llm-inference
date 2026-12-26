# Reading from fewer rows at once, in whole answers (E138)

Written on 26 December 2026, before any run of this test. The results will be in `results.md`, beside this file.

**Question:** how much faster does the 9B write **without a helper** in continuous writing, if its graphics unit reads from 256 rows of a matrix at once (`GGML_VK_RM_KQ=1 GGML_VK_MMV_LARGE_M=300000`), against `server-default`?

**Why:** on the hot laptop, single tokens took 11.8 and 15.7% less time this way (E136), and the results of single GPU steps stayed right (E137). Both were short tests of passes, not of answers.

**What it is not:** it never replaces `server-default` as the baseline. Both switches act on passes of 1 token only, so they add nothing to DFlux, which checks 8 tokens at once. **Every speed comes from a laptop with one RAM stick,** with thinking off.

## Setups

| Setup | What it is |
|---|---|
| `server-default` | Official engine, no helper |
| `server-own-few-rows` | The same settings, with the own `ggml-vulkan.dll` (`engines\llama.cpp-b13683-own`, patches 0001 to 0003) and the two switches. No word table, no other switch, no helper |

The file has to be the one that passed E038 and E137: its SHA-256 starts `2a2cecdb70ed8b99`. The harness records the hash, but does not compare it for this folder, so look at it before the start.

**The harness proves that both switches are on:** the engine's log has to say `ggml_vulkan: GGML_VK_RM_KQ=1` and `ggml_vulkan: GGML_VK_MMV_LARGE_M=300000`, or the run fails. The lines say that the values were read, not which shape a matrix got.

## No run with every switch off

It would show that the build alone changes nothing. It is left out:

- It costs 37.5 minutes, a quarter more.
- At most 2% is expected, and one run shows 10% at best.
- Single passes with the file and every switch off were as fast as the official ones (E036: -1.1% with 1 token, +0.3% with 8), and E093 asks the same question in whole answers.

**It comes back if the gain is below 1.08x,** where a few percent from the compiler would matter. Until then, every result names the other build.

## Order

default, few rows, default, few rows, default: the baseline opens every round and closes the session, as the [rules](../../experiments/RULES.md#noise) say. Both setups have the same middle in time, so a steady drift cancels out. These are **two rounds**, five timed runs.

### Three rounds

**Decided:** a third round follows only if both runs of the setup beat all runs of `server-default` by at least 3%. The [rules](../../experiments/RULES.md#noise) need **three rounds** for a confirmed gain, so with two, `compare` says "inconclusive" whatever the figures are. The two lines for a third round are in `blocks.toml`: default, few, default, few, default, few, default. It adds few rows and a closing default, 75 minutes.

## Before the first timed run

In this order:

1. **The entry:** copy the line of `new-entries.toml` into `bench\config.toml`.
2. **First start,** with the tiny model: `python -B bench\bench.py run smoke-server-default smoke-server-own`.
3. **The ten questions** (block `questions`), with the RAM filled once before.
4. **A normal value for passes of 4 tokens** in `NORMAL_MS` in `bench\bench.py`. The switches do not act on these passes, so about 175.0 ms is expected, the value of `server-default`. The value is 176.3 ms x (1 + the share that `stops_model.py level` prints for the run of the questions). If it is more than 3% above 175.0, repeat the questions once, and the lower value counts. It must not be above 178.9. Then `python -B bench\test_bench.py RunMemory`, a dated sentence in the rules, commit and push. **This changes the harness:** only when no session is half done.
5. **The texts:** all 20 prompts once with each setup, not timed, then compare. E137 checked single steps, never the word table at its full size.
6. **The ledger row** below, committed and pushed.

**If all 20 texts are identical,** say so. **If some differ,** that alone says nothing about quality: report how many, ask for the near-ties at the first different token, and let reading back judge. A fault there (or a failed exam) ends the test.

## Commands

All from the project folder, after the entry is in `bench\config.toml`.

```powershell
python -B bench\bench.py run smoke-server-default smoke-server-own
python -I -B bench\fill_ram.py 10240
python -B results\phase-1\session.py --folder results\few-rows questions
python -B research\stops_model.py level RUN-OF-THE-QUESTIONS
python -B bench\bench.py run server-default server-own-few-rows --cooldown-limit 0
python -B bench\bench.py compare server-default server-own-few-rows
```

The timed part, with the RAM log beside it:

```powershell
python -I -B research\ram_clock.py log results\few-rows\ram-1.csv.gz
python -B bench\watched_run.py results\few-rows\others-1.csv python -B results\phase-1\session.py --folder results\few-rows headline read-back
python -I -B research\ram_clock.py stop
```

Every start needs new file names. To stop after the current run: `New-Item results\few-rows\STOP`.

## Time

| Step | Minutes |
|---|---|
| First start | 1 |
| Filling the RAM and the ten questions | 7 |
| Normal value, its test, commit | 5 |
| The texts, not timed | 20 |
| 5 timed runs of 37.5 minutes, and the clock check | 190 |
| Reading the texts back (an estimate) | 35 |
| **All** | **258, about 4 h 20 min** (with a third round: about 75 more, and more to read back) |

**No timed run touches 03:30 to 04:20;** the script waits by itself. Started by 00:20, the five timed runs end before 03:30. A scan of another program runs daily from about 09:00 for about an hour: no timed run beside it.

**Start conditions:** lid open, original charger, at least 13,500 MiB of RAM free, nobody using the laptop, the browser closed, no build, one engine at a time. Somebody looks in at least every 25 minutes, because a background run can be ended when RAM is low and nothing else happens.

**Invalid:** closed lid, no charger, clamped processor, or a failed run. Slow memory or other programs: repeated by the rules of the [first own session](../own-builds/plan.md). Baselines more than 20% apart: unstable, repeat.

## Draft of ledger row E138

| ID | Row | Idea | Prediction | Result | Verdict | Conditions | Likely reason | Evidence |
|---|---|---|---|---|---|---|---|---|
| E138 | H8, 11 | Without a helper, the 9B writes faster in whole answers if the graphics unit reads from 256 rows at once | **1.14x (1.05-1.25)** against `server-default`, median of the 20 speedups per prompt, continuous writing. **Limit:** at least 3%, **and** both runs of the setup faster than all runs of `server-default`, **and** the gap larger than the spread of those; the ten questions passed; no fault in reading back. Passing with two rounds means "goes on", not "confirmed" | No result yet | *Planned* | default, few, default, few, default; one RAM stick; thinking off; own `ggml-vulkan.dll` `2a2cecdb`, `GGML_VK_RM_KQ=1 GGML_VK_MMV_LARGE_M=300000` | | `results\few-rows\` |

**By the rules, also:** from 1.5x on, it is measured against the faster one. Confirmed needs three rounds.

## How to read the result

- **The gain depends on the state of the RAM.** On fast RAM, the two shapes differ by about 2.5% (E124); the large difference is on slow RAM. So give the mean GB/s of every run from the RAM log beside its speed (`ram_clock.py show FILE --run RUN.json`). The count of "slow readings" does not serve here: with few rows, the slow level lies above its window.
- **If the faster run of `server-default` is below 4.47 tok/s,** it is in the slow state seen on 26 December, where the gain should be largest. Report it "with a slow baseline", and repeat on another day before any statement about its size.

| Result | What follows |
|---|---|
| Limit passed | "Same model, now faster, without a helper", naming the own build and both switches. Never multiplied with, or added to, the gain of a helper |
| Confirmed over three rounds, both quality checks passed | The same, as a confirmed result on the tuning prompts |
| Under 3%, or the ranges overlap | No effect in whole answers, or inconclusive |
| Reading back finds a fault | Not used |
