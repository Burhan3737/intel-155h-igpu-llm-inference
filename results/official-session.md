# Official session: five setups, 20 prompts

**Status, 24 December 2026, 14:13: paused, because the laptop was needed.** Runs 1-8 and 10 are complete. Still open: runs 11, 12, 13, 15 and 16, about 1 h 50 min. They will join the same session, `20261224T142107Z`. All results so far are provisional. The predictions below were written before the start; a copy from 09:21 is in `results\raw\plans\`.

Laptop: Core Ultra 7 155H with **one 32 GB RAM stick**. Model: Qwen3.5-9B, `Q4_K_M`, the same file for every setup. llama.cpp build b13683.

## In short

- **Question:** how much faster than default llama.cpp are three kinds of drafting, and how does the processor alone compare?
- **First the quality check:** 10 questions per drafting setup. A setup that breaks answers is left out of the speed runs.
- **Then one complete round of all five setups.** Rounds 2 and 3 follow after a break, but only with the setups that are still in the race. The rule for that was fixed before any result.
- **One round is provisional.** Only three rounds can confirm a gain.

## Words

- **Token:** a word or a piece of a word. **tok/s:** tokens per second.
- **Drafting:** a small helper guesses the next few tokens, and the 9B checks them all at once.
- **Usable tokens per round:** the correct guesses plus the one token that the 9B adds itself. A **round** is one cycle of guessing and checking.
- **Speedup:** writing speed divided by the baseline's speed on the same prompt.
- **Own prompts:** the five that we wrote, one per type. **Drawn prompts:** 15 from the public set Spec-Bench, three per type. They are reported separately, because the developers of DFlash test on some of the public ones.

## The five setups

| Short name | Name in `bench\` | What it is |
|---|---|---|
| Baseline | `server-default` | llama.cpp without any tuning flags. It uses the integrated graphics chip (GPU) by itself |
| DFlash | `server-igpu-dflash` | A helper that guesses 7 tokens in one go |
| MTP | `server-igpu-mtp45k-n3` | A helper that guesses 3 tokens one after the other. Its word table is cut to 45,301 of 248,320 rows, which makes a guess cheaper |
| OpenVINO | `server-openvino-gpu-dflash` | llama.cpp built on Intel's OpenVINO, with DFlash. It needs another draft file, because it rejects the shortened word table |
| Processor | `server-cpu` | llama.cpp without the GPU, the second reference |

**MTP was swapped at 09:02, before any timing.** The plan first named `server-igpu-mtp98k-n3`, with 98,304 rows. The smaller table was chosen after its accepted guesses had been counted on our five own prompts, because a guess should cost less. Its word list comes from public English and code lists, not from our prompts. **Mention with every MTP result: the list covers English and code only, so other languages would gain less.**

## Order and duration

Runs 1 to 16 follow one fixed list: baseline, DFlash, MTP, OpenVINO, processor, three times, then the baseline once more. Setups that drop out after round 1 are skipped.

| Part | Runs | Expected duration |
|---|---|---|
| Clock probe, then the quality check: the reference (processor, asked twice) and the three drafting setups | | **35 min** (25-45) |
| **Round 1,** then a report | 1-5 | **1 h 50 min** (1 h 35 - 2 h 10): baseline 25, DFlash 14, MTP 16, OpenVINO 21, processor 32 |
| Break, see the notes | | about 70 min, from 11:30 to about 12:40 |
| Baseline again | 6 | 27 min |
| Rounds 2 and 3, if only DFlash and MTP go on | 7, 8, 11-13, 16 | **1 h 50 min** |
| The same, if every setup goes on | 7-16 | 3 h 40 min (3 h 10 - 4 h 20) |
| **Whole session,** without the break | | **4 h 40 min** if two go on, **6 h 30 min** if all do |

### Which setups go into rounds 2 and 3

This rule was fixed before any result. `session.py` applies it after run 5.

- **The baseline** always goes on.
- **A drafting setup** goes on if its median speedup over the 20 prompts is within 15% of the best drafting setup. It also goes on if it is the fastest of all setups for at least one prompt type (median of its four prompts, own and drawn together).
- **The processor** goes on if its median speed is at most 15% below the baseline's.
- **Every other setup stops** and is reported as "one round, provisional", with the reason. That frees time for the next experiments.

### Notes

- **How this was calculated:** 20 answers of up to 256 tokens at the predicted speeds, 5 s pauses, warm-up, loading, and 2 to 3.5 minutes of cooling per run. This morning, cooling took 1 to 3 minutes, even from 60 °C. Not known yet: OpenVINO's start-up time at full processor speed, and the length of the 15 drawn answers.
- **Break after run 5,** added at 09:24, before any timed run. The laptop is needed for other short tests and counts, because their results decide what comes next. It was planned for about 40 minutes and got longer, because the counts for new helpers were added (E042-E044 in the ledger). A `STOP` file, created during run 5, ended the first part and freed the engine lock. Run 6 opens the second part, in the same session. Every run starts by the same rule, on a cool and quiet laptop, so the break should not matter.
- **Pause after run 10,** at 14:12, because the laptop was needed. Run 11 was stopped by hand before its first measured answer. It is in the logs as failed (`20261224T190248Z_server-default_9f6e`) and will be repeated.
- **Why run 6 is a baseline:** it shows how much the laptop changed during round 1 and the break, and it opens round 2.
- **If the laptop is needed for something else:** a file named `STOP` in `results\official-session\` ends the session after the active run. To continue later in the same session, delete the file and start the first command below again.
- **The processor comes last in each round,** because it heats the laptop the most.
- **The order stays the same in every round.** This way the harness can also compare the helpers with each other.

## Commands

```powershell
# quality check, then all runs that are still missing. To continue after a break: delete the file STOP, then the same with a new log name (next: others-3.csv)
python -B bench\watched_run.py results\official-session\others-1.csv python -B results\official-session\session.py 16

# only if a run has to be repeated: its name and a baseline, after the last run and in the same session
python -B results\official-session\session.py 16 server-igpu-mtp45k-n3 server-default

# the tables; session.py also writes them to round-1.md and all-runs.md
python -B results\official-session\report.py
```

`session.py` calls the harness for every step. It adds five things: it holds the engine lock throughout, remembers what has been done so that a later call continues the same session, stops an engine that leaves less than 2 GiB of RAM free, leaves out a setup that fails the quality check, and applies the rule above.

## Rules, set before the start

- **First step of every call:** the clock probe. It must show that the processor runs at full speed under load. Under a minute.
- **Start of a run:** lid open, charger connected, sensors TZS0 at most 52 °C and TZS1 at most 45 °C, and the processor under 5% busy, all for 10 seconds. The quality check measures no speed, so it does not wait for a cool laptop.
- **The session stops** if the lid closes, the charger is unplugged, the baseline fails, or two runs in a row fail. A file named `STOP` in `results\official-session\` ends it after the current run.
- **Quality:** a setup with a wrong answer is left out and reported. The baseline then answers the same questions, to show whether drafting is the cause.
- **OpenVINO** only starts with at least 19,605 MiB of free RAM: its measured peak of 17,557 plus 2,048 to spare.
- **Disturbed answers:** other programs used more than 5% of the processor while the answer was written. **Disturbed runs:** more than 4 of the 20 answers were disturbed, or a virus scan ran. They stay in the data, are marked, and are repeated at the end of the session, followed by a baseline.
- **No run is stopped by hand.** The only exception so far is run 11, see the notes. If `session.py` stops an engine because RAM runs out, the run counts as failed, and `state.json` holds the reason.
- **`bench\` must stay unchanged until run 16.** Otherwise the harness refuses to add runs, and all three rounds have to run again.

## Predictions

**Speedup in writing over the baseline of the same round, with usable tokens per round in brackets:**

| Prompts | DFlash | MTP | OpenVINO | Processor |
|---|---|---|---|---|
| Own: code | 3.9 (5.5) | 2.5 (3.4) | 2.7 (5.0) | 0.9 |
| Own: factual | 2.0 (2.8) | 1.9 (2.6) | 1.4 (2.5) | 0.9 |
| Own: summary | 1.9 (2.7) | 1.8 (2.5) | 1.35 (2.5) | 0.9 |
| Own: creative | 1.45 (2.0) | 1.55 (2.1) | 1.0 (1.9) | 0.9 |
| Own: reasoning | 4.4 (6.2) | 2.55 (3.5) | 3.1 (5.6) | 0.9 |
| Drawn: code | 3.3 (4.5) | 2.4 (3.1) | 2.3 (4.0) | 0.8 |
| Drawn: factual | 2.1 (2.9) | 2.0 (2.6) | 1.5 (2.6) | 0.8 |
| Drawn: summary | 2.1 (2.8) | 1.9 (2.5) | 1.5 (2.5) | 0.8 |
| Drawn: creative | 1.6 (2.2) | 1.7 (2.2) | 1.1 (2.0) | 0.8 |
| Drawn: reasoning | 3.7 (5.0) | 2.6 (3.35) | 2.6 (4.5) | 0.8 |
| **Median of all 20** | **2.2** (range 1.9-2.7) | **2.0** (1.7-2.3) | **1.5** (0.9-2.3) | **0.82** (0.6-1.0) |

**Speeds of the two references:**

- **Baseline:** writes 5.3 tok/s at the median of the 20 prompts (4.5-6.0). It starts at 6.1 and gets slower during the run. It reads long prompts of about 1,000 tokens at 130 tok/s.
- **Processor:** writes 4.4 tok/s (3.5-5.5). It reads long prompts about three times as slowly as the GPU, at about 42 tok/s.

**Also expected:**

| Statement | How sure |
|---|---|
| No setup reaches 3x at the median of all 20 prompts | 90% |
| All three drafting setups pass the quality check | 80% |
| DFlash is the fastest of the five at that median | 65% |
| The baseline changes by less than 5% from run 1 to run 6 | 75% |
| OpenVINO with DFlash is slower than the normal build with DFlash | 70% |
| MTP is faster than DFlash on creative prompts | 75% |
| DFlash and MTP both go on to rounds 2 and 3 | 80% |
| The processor goes on | 45% |
| OpenVINO goes on | 25% |

### Where the figures come from

- **DFlash:** usable tokens divided by 1.49, the measured cost of a round in normal tokens (E019).
- **MTP:** divided by 1.43. Measured: checking 3 guesses costs 1.04 (E020). Calculated: 0.27 for guessing, 0.06 for catching up after a round, 0.08 for the rest.
- **Where this differs from the other estimate** (`results\drafting-ideas.md`)**:** its figures imply about 1.35 for a round of MTP. I add the 0.08, because the measured DFlash round (E019) took that much longer than its single passes explain. For a cool laptop it expects 1.95x at the median of our five prompts, 2.5x on code, 2.6x on reasoning and 1.6x on creative text. For DFlash it expects 1.92x, 3.7x, 4.2x and 1.4x. My DFlash figures for our own prompts are 5% higher, only because of the bonus below.
- **A bonus for heat:** 5% on own prompts and 10% on drawn ones, which come later in a run. The baseline writes for up to 45 seconds without a pause and slows down on a warm laptop. A faster setup finishes sooner and gains more from the pauses. **So these figures favour the faster setups.** They are not the figure by which 3x is judged.
- **Usable tokens:** counted earlier for the own prompts (DFlash in E001, MTP for E009). For the drawn prompts nobody has counted them yet, so those are guesses.
- **OpenVINO:** a guess, 0.7 times DFlash. No speed of this build is known. In its only test, the build needed 28 rounds for the first 64 tokens of the factual prompt, the normal build 23. But the two wrote different texts, so this does not show that the build guesses worse.
- **Processor:** 6.1 tok/s when cool, falling to about 4 in the night.

## What this session cannot show

- **The headline figure.** 3x is judged in continuous writing, without pauses. That comes later.
- **Why OpenVINO is faster or slower.** Two things differ from DFlash in the normal build: the engine build and the draft file. For that, `server-openvino-gpu` without drafting would have to run as well.
- **Slight losses of quality.** The 10 questions only catch broken answers.

## Results

### Round 1, provisional (24 December, 09:47 to 11:31)

**One round, one RAM stick, short answers with pauses of 5 s.** All five runs were valid, and all three helpers passed the quality check. That check is weak: only 6 of its 10 questions count, because the model gets the other four wrong even without a helper. All tables: `results\official-session\round-1.md`.

| Median of all 20 prompts | Baseline | DFlash | MTP | OpenVINO | Processor |
|---|---|---|---|---|---|
| Writing speed, tok/s | 5.64 | 13.52 | 12.72 | 7.07 | 6.04 |
| **Speedup over the baseline** | | **2.39x** | **2.24x** | **1.25x** | **1.04x** |
| Predicted | | 2.2 (1.9-2.7) | 2.0 (1.7-2.3) | 1.5 (0.9-2.3) | 0.82 (0.6-1.0) |
| Speedup over the faster reference of each prompt | | 2.30x | 2.19x | 1.22x | |
| Accepted guesses | | 33% | 58% | 32% | |
| Time per round, ms (without a helper: per token) | 177 | 237 | 210 | 452 | 166 |

**Rounds 2 and 3 go on with** the baseline, DFlash, MTP and the processor. These are runs 6-8, 10-13, 15 and 16, about 3 h 10 min (calculated from the times of round 1). **OpenVINO stops after one round, provisional:** its median is 48% below the best helper, and it is not the fastest for any prompt type.

- **The prediction for the processor was wrong.** It writes slightly faster than the baseline, not slower. It still reads prompts of about 1,000 tokens at half the speed, 65 against 130 tok/s.
- **OpenVINO guesses as well as the normal build, but each round takes almost twice as long.** The lower acceptance in the first single test was chance. It also needs 18 GB of RAM instead of 9.
- **Part of the gain comes from the pauses.** The baseline falls from 6.0 to 5.1 tok/s within an answer of about 45 seconds. Measured against its fast start, DFlash would reach 2.25x and MTP 2.11x.
- **DFlash is at 3x or more on 7 of the 20 prompts:** all four reasoning prompts and three of the four code prompts. MTP is ahead on factual, summary and creative prompts.
- **Three answers of the MTP run were disturbed** by other programs. Their rounds took at most 2% longer, and the limit is four answers, so the run is not repeated.
