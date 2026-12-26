# Official session: five setups, 20 prompts

**Status: complete.** Rounds 1 and 2 ran on 24 December 2026, 09:47-14:02, round 3 and the closing baseline run on 25 December, 01:03-03:02 (UTC-5). 14 valid runs in one session, `20261224T142107Z`. None was discarded. The plan and the predictions below were written before the start; a copy from 09:21 is in `results\raw\plans\`.

Laptop: Core Ultra 7 155H with **one 32 GB RAM stick**. Model: Qwen3.5-9B, `Q4_K_M`, the same file for every setup. llama.cpp build b13683.

## In short

- **Question:** how much faster than default llama.cpp are three kinds of drafting, and how does the processor alone compare?
- **DFlash writes 2.39x as fast as the default, MTP 2.24x,** at the median of 20 prompts, with the same model file. Both gains are confirmed over three rounds and on every prompt. They hold for short answers with pauses of 5 s.
- **The gain depends on the text.** With DFlash, it goes from 1.8x on creative prompts to 4.6x on reasoning.
- **DFlash against MTP: not decided.** DFlash was about 5% ahead at the median, but runs with the same helper were up to 13% apart.
- **The processor alone writes about as fast as the default** (1.05x, within the noise).
- **llama.cpp's OpenVINO build with DFlash gets 1.25x,** from one round only.
- **In round 3, everything that runs on the graphics chip was about 10% slower.** The likely reason was found only after the runs, see below. The speedups hardly changed.
- **Still open:** the quality of the answers, which only passed a quick check so far, and the speed in continuous writing, by which 3x is judged.

## The plan in short

- **First the quality check:** 10 questions per drafting setup. A setup that breaks answers is left out of the speed runs.
- **Then one complete round of all five setups.** Rounds 2 and 3 follow after a break, but only with the setups that qualify. The rule for that was fixed before any result.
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
- **Pause after run 10,** at 14:12, because the laptop was needed. Run 11 was stopped by hand before its first measured answer. It is in the logs as failed (`20261224T190248Z_server-default_9f6e`). It was repeated in the night, when runs 11, 12, 13, 15 and 16 ran in one go, on 25 December from 01:03 to 03:02.
- **Why run 6 is a baseline:** it shows how much the laptop changed during round 1 and the break, and it opens round 2.
- **If the laptop is needed for something else:** a file named `STOP` in `results\official-session\` ends the session after the active run. To continue later in the same session, delete the file and start the first command below again.
- **The processor comes last in each round,** because it heats the laptop the most.
- **The order stays the same in every round.** This way the harness can also compare the helpers with each other.

## Commands

```powershell
# quality check, then all runs that are still missing. To continue after a break: delete the file STOP, then the same with a new log name (others-2.csv and so on)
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
- **No run is stopped by hand.** The only exception was the first try at run 11, see the notes. If `session.py` stops an engine because RAM runs out, the run counts as failed, and `state.json` holds the reason.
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

**One RAM stick, short answers with pauses of 5 s.** All tables: `results\official-session\all-runs.md`; round 1 alone: `round-1.md` in the same folder.

| Median of all 20 prompts | Baseline | DFlash | MTP | Processor | OpenVINO (round 1 only) |
|---|---|---|---|---|---|
| **Speedup over the baseline, all rounds** | | **2.39x** | **2.24x** | **1.05x** | **1.25x** |
| In rounds 1, 2 and 3 | | 2.39, 2.41, 2.31 | 2.24, 2.25, 2.16 | 1.04, 1.02, 1.04 | 1.25 |
| Predicted | | 2.2 (1.9-2.7) | 2.0 (1.7-2.3) | 0.82 (0.6-1.0) | 1.5 (0.9-2.3) |
| Verdict by the [rules](../experiments/RULES.md#noise) | | Helped, confirmed on all 20 prompts | Helped, confirmed on all 20 prompts | No effect: within the noise. A gain of 13% or more would have shown | One round, indicative only |
| Speedup over the faster reference of each prompt | | 2.30x | 2.19x | | 1.22x |
| Writing speed over all rounds, tok/s | 5.41 | 13.52 | 12.72 | 5.89 | 7.07 |
| In rounds 1, 2 and 3 | 5.64, 5.60, 5.09; at the end 5.30 | 13.52, 13.55, 11.94 | 12.72, 12.91, 11.42 | 6.04, 5.88, 5.36 | 7.07 |
| Reading prompts of about 1,000 tokens, tok/s | 132 | 130 | 124 | 64 | 86 |
| Accepted guesses | | 33% | 58% | | 32% |
| Usable tokens per round | | 3.27 | 2.73 | | 3.21 |
| Time per round, ms (without a helper: per token), rounds 1, 2 and 3 | 177, 179, 197; at the end 189 | 237, 237, 268 | 210, 210, 237 | 166, 170, 187 | 452 |

**How the speedups are calculated:** for every prompt, the median over the rounds is divided by the baseline's speed on the same prompt. The median of these 20 figures counts. From 1.5x on, the rules compare with the fastest of the four baseline runs, so a slow round cannot make a gain look larger. Against the baseline's usual speed, DFlash would get 2.47x and MTP 2.31x.

**OpenVINO: use 1.25x,** not the 1.29x in the automatic table over all rounds. There, its one run from the fast first round is compared with a baseline that includes the slower round 3.

### By type of prompt

| Prompts | Baseline, tok/s | DFlash, tok/s | MTP, tok/s | Processor |
|---|---|---|---|---|
| Code (4) | 5.39 | 21.07 (**3.70x**) | 14.94 (**2.67x**) | 1.05x |
| Factual (4) | 5.38 | 11.92 (**2.08x**) | 12.34 (**2.17x**) | 1.05x |
| Summary (4) | 5.62 | 11.49 (**2.00x**) | 11.83 (**2.02x**) | 1.05x |
| Creative (4) | 5.45 | 9.93 (**1.80x**) | 10.78 (**1.91x**) | 1.06x |
| Reasoning (4) | 5.40 | 25.55 (**4.59x**) | 16.82 (**2.99x**) | 1.02x |
| The 5 own prompts | 5.62 | 11.99 (2.06x) | 12.53 (2.15x) | 1.08x |
| The 15 drawn prompts | 5.39 | 14.01 (2.54x) | 12.79 (2.29x) | 1.04x |

- **Single prompts:** DFlash 1.41-4.65x, MTP 1.75-3.06x, processor 0.96-1.11x.
- **DFlash is at 3x or more on 7 of the 20 prompts:** all four reasoning prompts and three of the four code prompts. The fourth code prompt gets 2.56x.

### DFlash against MTP: not decided

Only three rounds could answer this. The rule was fixed before the session: "A confirmed gain needs three alternating rounds (`--rounds 3`), ranges that do not overlap the baseline's, and a gap larger than identical baseline runs show in that session." Here, one helper takes the place of the baseline.

- **DFlash was ahead in every round,** by 5.5%, 4.4% and 4.6% at the median, and on 12, 12 and 11 of the 20 prompts.
- **But the ranges overlap.** The slowest and the fastest run of each helper are 12.8% apart, because round 3 was slower. This test could only have confirmed a gap of 13% or more.
- **`compare` calls it "No effect" either way:** MTP 0.949x with DFlash as the base, and DFlash 1.055x with MTP as the base, both within the noise. Until 25 December, it said "Inconclusive" for the second one, because it counted only two rounds there: DFlash always ran before MTP. Since then, a base run right after a run counts as well.
- **The prompts decide.** On 19 of 20, the same helper won all three rounds. MTP is confirmed as slower on eight (all four reasoning prompts, three code prompts and one creative prompt) and as faster on one, our own creative prompt. By type, DFlash writes 1.52x as fast as MTP on reasoning and 1.39x on code, the same on summaries, and 3-6% slower on factual and creative prompts. On our own five prompts, MTP is 4% ahead, on the 15 drawn ones DFlash 9%.

### Round 3 was slower

- **The baseline:** against run 1, run 6 was 0.5% slower at the median of the prompts, run 11 8.9% (5.4-12.1% on single prompts) and run 16, at the end, 5.7%. By `compare`, the four runs are 9.6% apart. Above 20%, the session would count as unstable.
- **Both helpers** were 10-12% slower than in rounds 1 and 2.
- **No run was discarded.** The rule for this is older than the session: report the drift beside every result.
- **The likely reason was found only after these runs** ([stops.md](../research/stops.md#round-3-of-the-official-session-slower-from-the-first-second-measured)). When a run starts, Windows hands out the memory for the model. If the free memory is broken up, the model probably ends up in many small pieces, and the graphics chip needs longer to find them (about 70% likely, not proven). In round 3, checking 4 tokens took 8% longer with the baseline and 15% longer with DFlash, right from the first seconds. In the last baseline run, it took about 4% longer. Reading prompts, which is mostly computing, was as fast as before.
- **A test after the session did not settle it** (E099 in the [ledger](../experiments/LEDGER.md)): the lasting slowdown was already gone when it began. It only showed a short one, in the first 4-5 seconds after loading, which was gone after the RAM had been filled once. From the next session on, the RAM is filled before every run, and the memory is checked before and after it.
- **The processor** began round 3 at its usual speed and slowed down from about the sixth answer on. For that, heat is the likely cause.

### Predictions and results

| Predicted | Result | |
|---|---|---|
| DFlash 2.2x (1.9-2.7) | 2.39x | Right. Within about 3% on the own prompts, but 24% too low on drawn creative and reasoning prompts, whose accepted guesses nobody had counted before |
| MTP 2.0x (1.7-2.3) | 2.24x | In the range, but 8-22% too low for all ten groups. A round costs 1.19 normal tokens, not 1.43 |
| OpenVINO 1.5x (0.9-2.3) | 1.25x | In the range, but too high for nine of the ten groups |
| **Processor 0.82x (0.6-1.0)** | 1.05x | **Wrong** |
| **Processor writes 4.4 tok/s (3.5-5.5)** | 5.89 | **Wrong.** The figure came from the night before, when it slowed down much more |
| **Processor reads long prompts at 42 tok/s** | 64 | **Wrong** |
| Baseline writes 5.3 tok/s (4.5-6.0) | 5.41 | Right |
| It starts at 6.1 and gets slower | 5.9 in the first answer, 5.5 in the last five (run 1) | Right |
| It reads long prompts at 130 tok/s | 132 | Right |

| Statement | How sure | What happened |
|---|---|---|
| No setup reaches 3x at the median of all 20 prompts | 90% | Right |
| All three drafting setups pass the quality check | 80% | Right |
| DFlash is the fastest of the five at that median | 65% | Right at the median, but not confirmed against MTP |
| The baseline changes by less than 5% from run 1 to run 6 | 75% | Right (0.5%). Nobody had expected the 9% in round 3 |
| OpenVINO with DFlash is slower than the normal build with DFlash | 70% | Right |
| MTP is faster than DFlash on creative prompts | 75% | Right at the median (1.91x against 1.80x), and on three of the four |
| DFlash and MTP both go on to rounds 2 and 3 | 80% | Right |
| The processor goes on | 45% | It did, so the prediction leaned the wrong way |
| OpenVINO goes on | 25% | It did not, as expected |

### Notes on the results

- **OpenVINO stopped after one round:** its median was 48% below the best helper, and it was not the fastest for any prompt type. It guesses as well as the normal build, but each round takes almost twice as long. It also needs 18 GB of RAM instead of 9. The lower acceptance in the first single test was chance.
- **Part of the gain comes from the pauses.** The baseline falls from 6.0 to 5.1 tok/s within an answer of about 45 seconds. Measured against its fast start, DFlash would reach 2.25x and MTP 2.11x (round 1).
- **The quality check is weak:** only 6 of its 10 questions count, because the model gets the other four wrong even without a helper.
- **Other programs disturbed four answers:** three in run 3 (MTP, round 1) and one in run 10 (processor, round 2). The limit is four per run, so no run was repeated for that.
- **The only failed run** is the first try at run 11, which was stopped before its first measured answer, see the notes above.
