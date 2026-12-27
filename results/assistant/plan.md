# U1 to U4: how long does a right answer take?

Written on 25 December 2026, in the afternoon (UTC-5), before any of these runs. **The limits were changed once, later the same afternoon and also before any run** ([what and why](#what-the-limits-can-show)). The results will be in a folder of their own beside this file, `results\assistant\<date>-<time>\`.

The main target of this project is 3x writing speed with the same model file. **This plan belongs to the [second list](../../experiments/IDEAS.md#a-second-list-the-most-useful-assistant-on-this-laptop), and that asks something else: how long does it take until a right answer is finished?** It compares other texts, other models, another engine and several chats at once. So **nothing here counts toward 3x,** and the results are always reported separately.

Two yardsticks:

- **Time to a finished answer:** from sending a question to the last word of the answer, by the clock of the script. Loading the model is not part of it.
- **Right answers per minute:** all right answers divided by the waiting time of all answers. A wrong answer costs its time and brings nothing.

**It is a first look, one round, with one RAM stick.** A difference under 10% stays inconclusive. The main evening has 10 starts of an engine and takes 2 h 48 min. Thinking is tested on another evening, in 1 h 49 min (both estimated). After one rehearsal, nobody has to watch them.

## What is compared

| Setup | What it is | Writing speed |
|---|---|---|
| `9b-dflux` | Qwen3.5-9B with the helper DFlux, the main setup of this project | 15.4 tok/s in short answers (measured, one round) |
| `minicpm5` | MiniCPM5-15B-A2.5B, a mixture-of-experts model, without a helper. Two short starts first find out whether merged GPU steps should be on or off, because llama.cpp has an open bug there (#35715). If the two are within 5%, the default stays, which is on | 14 tok/s (10-18, predicted in E054) |
| `lfm3` | LFM3-1.7B, a small model, without a helper | 35-45 tok/s (estimated) |
| `9b` | Qwen3.5-9B by default, for the eight chats of U4 | 5.4 tok/s for one chat (measured) |
| `9b-openvino` | The same 9B in OpenVINO's own engine, with its own converted file: without a helper, and with DFlash, or with MTP if DFlash does not start | Not measured yet |

**The questions:** [48 new ones](questions.toml) about everyday things, each with exactly one right answer: 8 facts, 7 sums, 6 conversions of units, 7 short texts, 7 puzzles, 7 about what code prints, and 6 picks from a list. The file gives the reason for every answer. The script checks them without any judgement, by the last line that starts with "Answer:". The tests of the script work the numbers out again and run the small programs.

**Every request:** temperature 0, no repeat penalty, nothing from the cache, and a pause of 5 s before it (in U4 before each batch). A question may take 1,024 tokens, one of the 20 tuning prompts 2,048, so that the answers end by themselves. An answer that reaches this limit counts as wrong, and a tuning prompt then drops out of the comparison. **Only the reports in U3 and the three batches of U4 are cut, at 256 tokens,** because there the speed counts. With thinking on, at most 512 tokens of thinking come on top (`--reasoning-budget 512`). **The makers of MiniCPM5 and LFM3 recommend other settings** (temperature 0.7 and 0.1, both with a penalty for repetition), so both models may do better than here.

## Predictions and limits

The predictions are estimates from measured speeds, with the range that should hold in 8 of 10 cases. They also stand in the [ledger](../../experiments/LEDGER.md), E129 to E132.

| Test | Prediction | Goes on if | Chance |
|---|---|---|---|
| **U1** (E129). Shorter answers, "Answer briefly." The 9B with DFlux, thinking off, every request with and without the sentence | The tuning prompts are finished 30% sooner at the median (15-45), the questions 35% (15-55). With the sentence, 5 more answers are wrong in all 144 pairs of the three models (from 1 fewer to 11 more). 2 of them are from the 9B (from 1 fewer to 5 more) | the 9B with DFlux finishes its answers at least 20% sooner, **and** at most 4 more are wrong in all 144 pairs together | 30%, and 10% for only one of the two kinds of text |
| **U2** (E130). Another kind of model. The 48 questions, thinking off, without the sentence | Right of 48: 9B 40 (36-44), MiniCPM5 38 (33-43), LFM3 30 (24-36). Right per minute: 6 (5-8), 6 (4-8) and 11 (8-14) | one of the two gets at least 20% more right answers per minute than the 9B with DFlux, **and** at most 4 fewer right answers, **and** the 90% range of the first figure lies above 1.0x | MiniCPM5 20%, LFM3 10% |
| **U3** (E131). Long inputs of 1,000 and 4,000 tokens | 256 tokens after 4,000 read ones: 47 s with DFlux (43-52), 24 s if a simple search first picks 1,000 tokens (22-27). OpenVINO: 54 s without a helper (45-62), 31 s with DFlash (26-40) | the wait for 256 tokens gets at least 20% shorter than in llama.cpp with the whole text. The search and OpenVINO with a helper are judged separately | Search 95%, OpenVINO 50%. DFlash starts there at all: 60% |
| **U4** (E132). Eight chats at once, the 9B by default | 31 tok/s in all (26-35). The 48 questions: 11 right per minute (8-14), but each single answer takes about 30 s (22-45) | they write at least 30 tok/s in all: the tokens of a batch, divided by the time from the first request to the last reply. The median of three batches counts | 50% |

**How these limits are read:**

- **U1:** if only the tuning prompts or only the questions are finished 20% sooner, it goes on for that kind alone. The count of wrong answers is always shown for each model as well. **If one model alone has more than 4 more wrong, the sentence is not for this model,** whatever the sum says. The pairs of MiniCPM5 and LFM3 come from U2, so without them, U1 stays open.
- **U2:** with less than 1.2x or more than 4 fewer right answers, a model is out. If only its range reaches down to 1.0x or lower, the result stays open, and more questions have to decide.
- **U3:** if no helper runs in OpenVINO, it is judged without one. The waits for 20, 64 and 1,024 tokens are shown, too, but they do not decide.
- **U4:** right answers per minute always stand beside it, because tokens are not a yardstick of this list. If they are under 1.2 times those of the 9B with DFlux one after the other, eight chats only help with texts that are needed at the same time anyway. The prediction is below the 35 tok/s of the idea list, because that is for writing alone. Here, reading the eight prompts counts, too, and so does the end of a batch, when some chats have finished already.
- **U2 with thinking on has no limit.** It only shows how the picture changes with at most 512 tokens of thinking. Prediction for the 9B, MiniCPM5 and LFM3: 43, 42 and 36 right of 48, and 1.4, 1.5 and 3.3 right per minute.

## What the limits can show

**The first limits came from the idea list. They were changed on 25 December 2026, in the afternoon, before any run.** The figures here are rough calculations.

1. **U1, at first: at most 2 more wrong of the 48 of the 9B.** Some answers change by chance, here assumed for 1 question in 10. Then a harmless sentence would have failed in about 13% of such tests, and one that spoils 1 answer in 10 would have passed in about 22%. With at most 4 more wrong in 144 pairs, it is 12% and 3%. That assumes that the sentence harms all three models alike, so the count for each model stands beside it. In one model alone, chance leads to more than 4 more wrong in only about 2% of such tests, and a sentence that spoils 1 answer in 10 in about half.
2. **U2, at first: only 20% more right answers per minute.** That rewards fast guessing. LFM3 would probably have passed with ten fewer right answers (85%), only because it writes two to three times as fast. Now a model has to be about as often right as the 9B, too. An equally good one has more than 4 fewer right answers in about 7% of such tests, one that is 10 points of 100 worse in about half, and one that is 20 points worse in about 90% (if two equally good models disagree on 1 question in 5). The range is there because the first figure is off by about 12% by chance alone: a model that is no better would reach 1.2x in about 5% of such tests, and one that is really 1.4 times as good would miss it in about 12%.
3. **U3, at first: "the whole wait",** without a length of the answer. With 20 tokens, almost all of it is reading, with 1,000 tokens, most of it is writing. So 256 tokens decide, as in the calculation behind the idea. OpenVINO is judged with a helper, because llama.cpp has one as well.
4. **U4, at first: "30 tok/s in all",** without saying how that is counted. Now reading counts, too, and so does the end of a batch.

## The order and the minutes

| Order | Test | Starts of an engine | Minutes |
|---|---|---|---|
| 1 | `u1` | The 9B with DFlux: 136 answers | 55 |
| 2 | `u2` | MiniCPM5 with both settings, 3 minutes each. Then MiniCPM5 (25) and LFM3 (17), with and without the sentence, and the 9B with DFlux again (15), so that the comparison lies close together | 63 |
| 3 | `u4` | The 9B by default: three batches of eight tuning prompts, then the 48 questions | 15 |
| 4 | `u3` | The 9B with DFlux (11), OpenVINO without a helper (12) and with one (12). Three questions about a made-up log book, with all of it and with the part that a search picks | 35 |
| **The main evening** | `all` | **10 starts, thinking off** | **168, or 2 h 48 min** |
| **Another evening** | `u2-thinking` | MiniCPM5 (43), LFM3 (21) and the 9B with DFlux (45), without the sentence | **109, or 1 h 49 min** |

- **The minutes are estimates.** They include filling and checking the RAM, cooling down and a warm-up. The idea list planned 3 h 35 min for U1 to U4.
- **Why this order:** first what is most likely to help. The two starts with OpenVINO need the most RAM and are the most likely to fail, so they come last. If the start of the 9B in U2 fails, its answers from U1 without the sentence stand in for it.
- **Start `all` by 23:30, at the latest at midnight, and `u2-thinking` by 1:00.** No part begins that would end after 3:20, because Windows may scan for viruses then. What does not fit any more is left out and can follow on another evening.
- **`u2-thinking` goes on in the folder of the main evening.** In a new folder, it first has to choose the setting for MiniCPM5 again, so it takes 1 h 55 min.

## Before the first run

1. **The predictions are on record:** the rows E129 to E132 of the ledger, this plan, the questions and the two scripts are committed and pushed.
2. **`python -B research\test_assistant.py` and `python -B research\assistant.py check` find no problem.** They need no engine and take about two minutes. When this plan was written, neither script had been run even once, because the laptop was in use.
3. **`python -B research\assistant.py trial`,** a rehearsal of about 20 minutes that somebody watches. Its speeds mean nothing. It is the first contact with several things that are only known from documents or source code:
   - the limit for thinking, with a helper and with MiniCPM5 and LFM3. The makers of LFM3 say that its switch for thinking [does not always work](https://huggingface.co/LiquidAI/LFM3-1.7B). `run.json` names every answer that thought although it should not, or too long
   - eight chats at once, and MiniCPM5 and LFM3 in this build of llama.cpp at all
   - inputs of 4,000 tokens and the helper DFlash in OpenVINO's own engine
4. **After the rehearsal, nothing changes in the questions, the predictions and the limits,** because it already shows answers to 8 of the 48 questions and to one of the three about the log book. The only exception is a plain mistake, which is then named here.
5. **Enough free RAM:** 19,000 MiB for OpenVINO, 15,000 for MiniCPM5, 13,500 for the rest. So a browser and other large programs are closed first. OpenVINO may leave only 3 to 4 GB free while it runs.
6. The lid is open, the charger is connected, and nobody uses the laptop.

## The rehearsal of 27 December 2026

It ran from 11:07 to 11:27 (UTC-5), before the main run. **Nothing was changed after it: not the questions, the predictions, the limits or the setups.** Its figures are no results. What was known before the main run because of it:

- All parts work except the two with OpenVINO. They were left out, because 18,195 MiB of RAM were free and they need 19,000. Under the same conditions, the main run will leave them out, too.
- All checked answers were right.
- MiniCPM5 wrote 7.0 tok/s with merged GPU steps and 14.8 without.
- **MiniCPM5 takes 9 to 11 s to read 40 to 60 tokens,** every time, with both settings where both were tried. The 9B takes 0.7 to 0.8 s. Read one after the other at its writing speed, they would take about 4 s, so something in this build handles short inputs of this model badly. It will probably miss the limit of U2 because of that. The cause is a question for row 13.

## Start, stop, go on

```powershell
python -B bench\watched_run.py results\assistant\others-1.csv python -B research\assistant.py all
python -B bench\watched_run.py results\assistant\others-2.csv python -B research\assistant.py u2-thinking --folder results\assistant\<folder>
```

The first line is the main evening, the second one the other evening. `watched_run.py` waits until the laptop is cool and quiet, at most 20 minutes, and then records how much other programs use. **Every start needs a new file name:** `others-3.csv` and so on. Exit codes: 0 means that everything is complete, 1 that something is missing, 3 that nothing was started.

| To | Do this |
|---|---|
| run only one test | Write `u1`, `u2`, `u4` or `u3` instead of `all` |
| stop at once | `python -B research\assistant.py stop` in another window. Closing the lid does the same |
| go on | Add `--folder results\assistant\<folder>`. Complete parts are left out, the others start again |
| choose the setting for MiniCPM5 by hand | Add `--minicpm5 default` or `--minicpm5 no-fusion` |
| judge the answers once more | `python -B research\assistant.py report` |
| ask any single setup all questions, both ways | `python -B research\assistant.py one 9b`, also with `--thinking` |

- **The script stops by itself** if the lid is closed, the charger is disconnected or the virus scan could begin. It also ends an engine that leaves less than 2 GiB of RAM free or takes far too long.
- **A part that fails is repeated once.** For OpenVINO with DFlash, the second try uses MTP instead.
- **Before each part,** the RAM is filled once and a probe checks the memory, as before every timed run ([RULES.md](../../experiments/RULES.md#the-state-of-the-memory)). Only the two short starts for MiniCPM5 go without that. If the passes of the 9B with DFlux were slow anyway in U1 or U2, the report says so, but that part is not repeated by itself. For the other setups and for U3 and U4, the script does not check this afterwards.
- **If other programs disturbed more than a fifth of a part's answers,** the test is repeated in a new folder, and both results are named.

## What happens with a result

| Result | Next step |
|---|---|
| U1 goes on | Two more rounds on other days for the times. A person compares ten pairs of texts without knowing which is which |
| U2 goes on for a model, or stays open | 48 further questions for it and the 9B, written before anybody has looked at its wrong answers |
| U3, search | Real documents, and questions that use other words than the text |
| U3, OpenVINO | Three rounds, and the ten quick questions for its answers |
| U4 goes on | One long answer whose points are written side by side. Then 16 chats with the patch P9, which makes passes of 9 to 16 tokens much cheaper (E120) |
| Something ends | Its ledger row says which effect the test could have shown at the smallest |

**Every result names** the single RAM stick, "one round", temperature 0, and the makers of the helper: DFlux is by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University ([arXiv 2611.33004](https://arxiv.org/abs/2611.33004)). No licence is stated for its weights, so they are used for measurements only. The answers to the three summary prompts with news articles stay in `results\raw\` and are not published.

## What this cannot show

- **Whether a shorter answer is as useful.** For the 20 tuning prompts, the script only finds plain faults, such as an empty answer or one that repeats itself.
- **Unchanged quality.** So far, DFlux has passed only the quick check: ten questions, of which six counted (E047). The reading back of its texts and the exam are open, and this test replaces neither.
- **Small differences between models.** With 48 questions, two models have to differ by about 15 points of 100 before it is clear.
- **Long use without pauses.** There, DFlux writes 10.9 instead of 15.4 tok/s (measured, one round), and the others will slow down as well.
- **Exactly equal conditions in U2.** MiniCPM5 and LFM3 answer twice as many questions per start as the 9B, so the laptop is warmer on average. That should only work against them, probably by a few percent.
- **How fast MiniCPM5 is in general.** That stays the question of row 13.

**Left out:** the 9B by default with the 48 questions, because DFlux is the main setup. `one 9b` does it in about 47 minutes, with thinking in 3 h 20 min. Also left out: thinking together with the sentence, the 48 questions in OpenVINO, because U3 is about the wait, and the makers' recommended settings for MiniCPM5 and LFM3.

## What the script adds to the test programs in `bench\`

`research\assistant.py` uses the functions of `bench\bench.py` for the engines, the RAM, the cooling and the sensors, and changes nothing there. Four things it does by itself:

- LFM3 has no entry in `bench\config.toml`, so the script holds its file name and its hash.
- `bench.py` cannot send its long chats to OpenVINO's server. The script sends its own long inputs as ordinary questions.
- Every request goes through the chat endpoint, so the engine uses the chat format inside the model file. The formats in `config.toml` are not needed, and the script skips their check at the start.
- The reading time lasts until the first text arrives, by the same clock for both engines, because OpenVINO's server reports no times.

## Sources

- ["Answer briefly."](https://arxiv.org/html/2506.08686v2) at the end of a request: 38% shorter answers on average, over 12 models and five sets of data. Its measure of quality compares words with a sample text and does not count right answers.
- `--reasoning-budget`: the [README of llama.cpp's server](https://github.com/ggml-org/llama.cpp/tree/b13683/tools/server) and `common/reasoning-budget.cpp`, both at b13683. By the source code, it also works with a helper.
- [LFM3-1.7B](https://huggingface.co/LiquidAI/LFM3-1.7B) and [MiniCPM5-15B-A2.5B](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B): the makers' settings and their switches for thinking.
- The speeds of this laptop: [LEDGER.md](../../experiments/LEDGER.md), E020, E024, E030 and E047. The other calculations: [field-map.md](../../research/field-map.md).
