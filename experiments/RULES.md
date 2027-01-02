# Experiment rules

How tests are run and when we stop. [PLAN.md](PLAN.md) holds the numbered tests, [LEDGER.md](LEDGER.md) what was tried, [IDEAS.md](IDEAS.md) what is left. The project state is in `CONTEXT.md`, which stays out of the repository.

The exact definitions, thresholds and counts are our own choices. **The measuring method was adopted on 24 December 2026, before any drafting speed had been measured,** after an independent review: `research\method-review.md`.

## Target

**3x writing (generation) speed over `server-default`, in continuous writing.** All of these must hold:

- the same model file, `Qwen3.5-9B-Q4_K_M.gguf` (SHA-256 starts `03b74727a860a563`)
- both setups write without pauses: 5 minutes of warm-up, then at least 25 measured minutes, with the same 20 prompts in the same order
- the median of the 20 per-prompt speedups, never the best prompt; the figures of every prompt type are published
- confirmed on held-out prompts that no tuning run has used
- both quality checks passed: [reading the answers back](#reading-the-answers-back) and the [quality exam](#quality-exam), which decides alone if the first one stays open; the ten questions in `research\models.md` are only a quick first check

2x is recorded as an intermediate result, and work continues. It also continues after 3x: see [When to stop](#when-to-stop).

**Why without pauses:** a pause brings back the fast start of an answer, and a faster setup finishes its whole answer within that stretch. With equal pauses, a real gain of 2.6-2.7x would be reported as 3x. The speed of short answers is published beside the headline and labelled as such.

**Which answers count:** every answer completed inside the measured time. A prompt's speed is its total tokens divided by its total time. Counting only first answers would measure the faster setup during the cooler, earlier part of the run and flatter it.

**Exception: setups that remember earlier answers** (most n-gram drafting, rows 7 and C6). A repeated prompt would let them copy their own earlier answer, so the scripts refuse them in continuous writing. If one becomes a finalist, it gets its own comparison: only first-time answers count, for both setups, and the warm-up uses other prompts.

**Two gains are always shown side by side:** the official one over `server-default`, and the one over the faster of `server-default` and `server-cpu`. Which of the two is faster is judged in the headline round on the tuning prompts, so in continuous writing and not on short answers. Only if `server-cpu` is faster there does it join the final confirmation, which then takes about 5.5 instead of 4 hours (calculated).

**Prompts:** 20 for tuning, 4 per type: our own one plus three drawn from Spec-Bench, a public set, by a fixed rule and seed (`research\prompt-selection.md`). In short-answer runs, each is asked once per run; in continuous writing, both setups go through them in the same order until the time is up. The held-out set is built the same way. No prompt is swapped by hand. **Our own ten prompts are always reported separately too:** 24 of the 30 new ones come from MT-bench and GSM8K, on which the DFlash developers test, so the public prompts could flatter drafting. Name two more weaknesses when publishing: all ten coding prompts of that set are used, and whoever chose the categories could see our earlier results per type (`research\prompt-selection.md`, section 8).

**What 3x takes:** with DFlash, **about 4.0 usable tokens per drafting round**, meaning accepted guesses plus one, so about 3 of 7 guesses must be accepted on average. Basis: a round costs as much as 1.33-1.37 normal tokens (E025, the three rounds of the official session, median of the 20 prompts, short answers with pauses). In the short first session, it was 1.49 on the factual prompt, which made 4.5 (E019), and before any measurement 4.5-6.6 was calculated. The draft's author measured 3.83 usable tokens on an RTX 4090, but only with IFEval, a test of following instructions, so that may not be comparable with our 3.23. **In continuous writing, it takes more, because the RAM gets slower:** there, a round costs about 1.55 normal tokens with DFlash and 1.6 with DFlux (E047, one round), so 3x takes about 4.6 and 4.8 usable tokens per round. DFlux gets 3.67 so far.

## The loop

1. Take the next idea from `IDEAS.md`. Research orders the queue; **only a measurement on this laptop closes an idea.**
2. Write its ledger row, with the prediction, and commit it, both **before** running it. If a row gets several predictions, **the last one from before its first run counts.** All of them are scored, and a later one says what was already known. (Added on 25 December 2026, see [Noise](#noise).)
3. Run it against the baseline, one benchmark at a time, **with the lid open**, on AC power, and with no other local program beside it (see [Noise](#noise)).
4. Check speed, then quality.
5. Record the verdict, conditions, likely reason and evidence path, and commit them. Failures count as much as gains.
6. Never drop a setting only because it did nothing alone. Retest it in combinations.
7. Update `IDEAS.md`, and `CONTEXT.md` if the state changed. Repeat.

## Noise

- **Two runs of our real setup can be almost equal, but a whole round can also be slower.** Prompt by prompt, `server-default` was 0.5% slower at the median in round 2 of the official session than in round 1 (at most 2.0%), but 8.9% slower in round 3, in the following night (at most 12.1%). The likely reason is how Windows hands out the memory for the model (E099). In the short first session, two `server-default` runs differed by only 0.2% on one prompt; but in the night, two identical runs differed by up to 18% per prompt type. So every session needs its own baseline runs. The 8% in older notes (88.0 and 80.9 tok/s) comes from a tiny model, on the CPU, in another tool.
- **Seen on 26 December 2026:** the same `server-default` wrote 15% slower than one day before (4.05 against 4.70-4.80 tok/s, E047 and E089), while the RAM delivered 23.2 instead of 26.4-27.0 GB/s and the chip drew less (16.4 W). The cause is unknown. **So a speedup needs baselines from several rounds, and the baselines of its session are compared with those of earlier sessions.**
- A single-round difference under 10% is **inconclusive**.
- **Less than 3% always counts as noise,** even if the baseline runs of a session agree better than that. Two runs can agree by luck, and the check of the memory alone lets 2% pass.
- **The baseline opens every round and closes the session. In every second round, the other setups run in reverse order:** A B C, A C B, A B C, A. So the middle of each setup's runs lies at almost the same time, and a laptop that gets steadily slower favours none of them. (This rule, the one before it, the one about several predictions and the wording for the final result were added on 25 December 2026 after an outside review, [study-review.md](../research/study-review.md). At that time, the first two of the five long runs of E047 were known.) **Corrected on the same day, after four of the five and before any run had used it:** the first version turned the baseline around as well (A B B A A B A). Then the middle of a helper's runs comes 1.5 runs earlier than the middle of the baseline's, and a steady slowdown flatters the helper, by 0.2-1.2% at the drift of the official session (calculated). **How a round is counted since then:** a finished run of a setup and a finished run of the baseline right before or after it. Other setups may lie in between, and every run belongs to one round only. So a mirrored list such as A B C B A holds two rounds for B and one for C.
- **For differences under 10%, single passes in turns are the better tool:** they showed 2% within two minutes (E037), while a round of whole answers cannot.
- **A confirmed gain** needs three alternating rounds (`--rounds 3`), ranges that do not overlap the baseline's, and a gap larger than identical baseline runs show in that session.
- **Rerun the baseline at the end of each session, and report its drift beside every result.** A gain must be larger than the spread of the baseline runs. If the slowest and the fastest of them are more than 20% apart, label the session "unstable, repeat before relying on it". Compare gains of 1.5x or more with the faster baseline run.
  - **Changed at 07:38 on 24 December, before any real comparison was measured.** The old rule discarded sessions with more than 5% drift, except for gains of 1.5x or more. In a simulation, it threw away 13% of the sessions at low noise and 70% at the noise of our two baseline runs in the night. In return, it prevented only a few false gains: at that high noise, a setting without any effect looked like a gain in 0.4% instead of 0.6% of the sessions, and at lower noise there was no difference. That does not justify losing so many sessions (`bench\simulate_rules.py`, table in `bench\README.md`).
- **Give TZS1 with every speed, and compare GPU runs only at similar values.** TZS1 is the second temperature sensor, probably on the board. In both older GPU runs, each degree between 58 and 62 °C went with about 0.2-0.4 tok/s less (`research\new-angles-hardware.md`). **It is not a reliable sign of the slowdown:** in the first session, that came at only 54-58 °C, after about 6 minutes without a pause (E021).
- **Beside every "no effect", state the smallest gain the test could have shown.**
- The best of many runs is partly luck, so rerun every search winner before believing it.
- **A variant that was put together after looking at the results never counts as passed on the same data.** It is a new hypothesis, so it gets a new ledger row, with its prediction and limits written first, and new data. The case behind this rule: a changed form of N10 had no miss in the very data that had just ruled out the planned form (E033).
- **Every benchmark needs an open lid, from start to end, also overnight.** A closed lid caused the CPU clamp of 24 December: it holds the whole chip at about 8 W instead of 28 W. The scripts check the lid, and record lid state, chip power and whether someone is using the laptop.
- **No timed run while the battery is charging** (added on 27 December 2026, before the next timed run). In every earlier long run with a record of the battery, it was neither charging nor discharging (`battery_mw` was 0 from start to end), so a run during charging would not be comparable. In a rehearsal of the heat test while it charged with about 56 W, the RAM fell to about 17 GB/s and stayed there after the extra heat was off. A rehearsal is no result, and whether the charging had a part in that is open. **It does not explain the slow state of the earlier sessions,** because the battery was idle in them.
- **During timed runs, nobody starts a local program or does anything heavy on the laptop.** Git is a local program, too, so commit between runs. Reason: just two threads reading RAM nearly halved the GPU's writing speed, from 169 to 319 ms per token (E034). So even one small program that reads a lot of memory spoils a timed run. **In the timed runs from 01:00 to 14:41 (UTC-5) on 25 December 2026,** a browser with 24 processes stayed open in the background, 3.6 GB of RAM, in every run of both sides (found afterwards).
- **A run with a clamped CPU is invalid,** whatever its status says. The sign in its JSON: `cpu_performance_pct` stays near 38 under load; in the clean GPU run, no answer had a median below 81. The current harness fails such runs (clock guard) and takes the prompt types in turns, so that slow drift does not hit only the later ones.
- **A GPU can slow down unseen.** In warm baseline answers, writing fell by about a quarter while every logged value hardly moved. So every run must log the GPU's clock and the reason for its limit (`bench\gpu_sensors.py`).
- **A run stopped by hand counts as failed** and is named in the report. In the final confirmation, it blocks the comparison.
- Keep failed and repeated runs in the logs.

## The state of the memory

Some runs on the graphics unit are 4-16% slower from their first second to their last, whatever the settings are: four in round 3 of the official session, two in the first night and two quality runs ([stops.md](../research/stops.md)). Likeliest cause, not proven: Windows hands out the memory for the model in many small pages. **Fixed on 25 December 2026 at 03:35 (UTC-5), before any timed run of E047, for every setup alike:**

1. **Before each timed run,** the RAM is filled once (at most 14 GiB, and at least 10 GiB stay free) and given back. The laptop cools down, and a probe with the plain 9B in the official engine times 40 passes of 4 tokens. Of the last 20, the time that only one in eight stays below has to be at most 176 ms. Normal loads show 172-175 ms there, slow ones about 180 or more. Otherwise, all of this starts again, three times at most, and then the run fails. (First written with the median. Changed at 03:51, still before any timed run: short disturbances moved the median by up to 2 ms, so chance would have decided. Now it only stops a load whose passes are all slower.)
2. **After each timed run** with weights on the graphics unit, its own passes of 4 tokens are checked in the engine's log. If they are more than 2% slower than normal, the run is repeated once, right away, **whatever its writing speed was,** and the new run counts. If that one is slow as well, it still counts, with a note. Normal is the value of the same setup in rounds 1 and 2 of the official session. For a new setup, it is the highest of the three known values, about 179 ms.
3. **The report names every repeated run, with both values.** Runs from before this rule stay as they are.
4. **Added on 25 December 2026, before E089-E093: setups with own engine changes get normal values of their own,** because their passes of 4 tokens are shorter, so slow memory could stay unnoticed. The values come from the logs of their ten questions and are entered before the first timed run ([plan](../results/own-builds/plan.md#normal-values)). Entered on 26 December 2026, before that run: 153.4 ms for `server-both-dflux-all`, 172.6 ms for `server-both-dflux-no-n10` and 176.5 ms for `server-igpu-dflux-blocktime1`. **Entered on 26 December 2026, 08:25, before the first timed run with P12 (E139):** 158.7 ms for `server-p12-dflux-all` and 177.4 ms for `server-p12-dflux-off`, each the lower one of two rounds.
5. **Changed on 25 December 2026, 14:40 (UTC-5), before any further timed run:** at least 10 GiB stay free while the RAM is filled, instead of 2, so about 10 GiB are filled instead of 14. With so little left, a running program was once ended from outside (E047, 10:56). The probe decides as before, and no result of a probe has been seen with the new amount.

Why 2%: all ten normal runs so far were within 0.6% of each other's level, and all eight slow ones at least 4.4% above it.

## Official session of 24 December: fixed before any result

Plan, predictions and commands: `results\official-session.md`.

- Rounds 2 and 3 follow round 1 after a break of about 40 minutes for short tests, unless the laptop is needed for something else. (The break was added at 09:24, during the quality check. The first plan had none. A build was planned for it, too, but was only made later, while round 3 was paused.)
- **Which setups continue after round 1:** a drafting setup, if its median speedup is within 15% of the best one, or if it is the fastest for at least one prompt type. `server-cpu`, if it is at most 15% slower than `server-default`. All others are reported as "one round, provisional".
- `bench\` stays unchanged until the session is over, so the second merge waits.

## DFlux and thinking on: fixed before any timing (E047, E048)

Decided on 24 December, during the official session. Predictions and commands are in the two rows of [LEDGER.md](LEDGER.md).

- **DFlux becomes the main setup** if it passes the quality check and its median is above our DFlash's in the same session by more than the spread of the baseline runs. For the first timed run, which has only one baseline run, the spread measured in the official session is the yardstick; the headline round runs the baseline twice. Otherwise our DFlash stays. If short answers and the headline disagree, the headline decides.
- **This only chooses the setup.** It rests on one round, so it is no result to publish, and a difference below 10% stays inconclusive (see [Noise](#noise)).
- **"3x with thinking on"** may be said only if all four hold: the median in continuous writing is at least 3.00x, the gain is larger than the spread of the baseline runs, quality is passed, and the held-out prompts confirm the result. Anything below is given with two decimals and never rounded up to 3x. Predicted: 2.9x (2.5-3.3x), and 35% that it reaches 3.00x.
- **It always stands beside the main figure with thinking off, never instead of it,** together with the time to a finished answer. We always say both that thinking on is the model's default and that temperature 0 is not what its makers recommend.
- **Answers that reach the token limit do not count,** on either side. The limit is 4,096 tokens, for thinking and answer together. If more than 2 of the 20 answers in the count before the timing reach it, it is raised for both sides.
- **With thinking on, both sides are measured for the same time, at least 160 minutes** instead of 25 (added on 24 December, before any of these runs). `server-default` needs about that long for the 20 answers, our DFlash only about an hour. If each side stopped once it had answered them all, our DFlash would be measured while the laptop is still cooler, and that alone would add 4-7% (simulated). The exact time is fixed after the count and before the first timed run: all tokens of its 20 answers divided by 4.6 tok/s, the slowest speed predicted for `server-default` (E047), rounded up to the next ten minutes. `compare` refuses runs with different times.
- **Changed on 25 December 2026, before the count and before any timed run with thinking on: the long comparison (more than 9 hours) has to be earned by the count.** In the long runs of E047, a DFlash round costs as much as about 1.55 tokens of `server-default` (325 against 210 ms, by hand). So 3.00x takes about 4.6 usable tokens per round. The count on the 20 prompts has to reach at least 4.5 at the median. Otherwise, a short comparison with the set `five` on each side is enough. It is labelled "indicative only", and "3x with thinking on" is then ruled out.

## Reading the answers back

The first of the two quality checks, for the headline runs with thinking on and off. Fixed on 24 December, before any headline run. Where it comes from: `research\better-drafts.md`, "How to check quality with thinking on".

- **How:** the plain 9B reads every answer back, thinking included, and each token is compared with its own first choice at that place. At temperature 0, a helper may change how fast the tokens come, but not which ones.
- **A token is clearly wrong** if another one scores more than 0.32 higher. That is about as much as the 9B's own 4-bit compression shifts such a gap (E010).
- **Passed:** per 10,000 tokens, at most 1.5 times as many clearly wrong ones as in the default's own texts, plus 1. The default's texts are the measure, because reading in large portions rounds differently from writing. They are counted first, and that number is saved before any text written with a helper is read.
- **Above this limit, with thinking off:** the helper has failed only if one without any fault would get such a result in less than 5% of cases. Otherwise the check stays **open,** and the [exam](#quality-exam) decides. The script follows this rule: it then says OPEN, and prints the chance beside every verdict. **Added on 24 December, before any count.** Reason: with thinking off, the default writes only about 8,000 tokens per round, so a helper without any fault would miss the fixed limit in 15-25% of cases (calculated). Example, also calculated: if the default has no clearly wrong token, a helper with 18,000 tokens passes with 0 or 1, stays open with 2 to 8, and fails from 9 on.
- **Above this limit, with thinking on:** failed. The fixed limit stays, because the default writes far more there, about 40,000 tokens (predicted), and a helper without any fault would miss it in only 1-5% of cases (calculated).
- **The script is `research\read_back.py`.** Its self-test (`check`) passed on 24 December and is repeated after the second merge. Before the first count comes a trial with the real engine (`trial`): 20 wrong tokens are put into three answers, and it has to find all of them. The trial passed on 25 December: it found all 20.
- **It does not replace the [quality exam](#quality-exam).** A setup with thinking on takes the exam with thinking off, because the exam refuses `+thinking`.

## Quality exam

The second quality check, part of the final confirmation. Its rules were fixed on 24 December, before any drafting setup had taken it. (They changed once, also before that: at first, 3 extra mistakes led to a second exam, too. The reason is in the `README.md` of `bench\`.) The ten questions in `research\models.md` stay as a quick first check: they catch broken answers, but only six of them counted on 24 December, and six questions miss a setup that spoils one answer in ten in 53% of cases (calculated).

- **48 questions of our own,** written in `bench\`. The exam passes its tests with the stand-in engine (all 221 tests of that folder, 22:24 on 24 December). It also ran from the first question to the verdict with the real engine and the tiny model (21:14 the same day), but not with the 9B yet.
- **Only the questions that `server-default` gets right are counted,** and at least 20 are needed. With fewer, there is no verdict.
- **`server-cpu` takes the exam too.** It shows how many answers change only because another chip rounds differently, so its mistakes are the measure:

| Wrong answers beyond those of `server-cpu` | Verdict |
|---|---|
| 0 or 1 | **Passed** |
| Exactly 2 | **One second exam** with new questions. The setup passes if it gets no more of them wrong than `server-cpu`; otherwise it has failed |
| 3 or more | **Failed** |

- **Until a setup has passed both checks, nothing is published as checked for quality.** If [reading the answers back](#reading-the-answers-back) stays open, a passed exam is enough.

## Commits

- **Who:** whoever runs a test also commits it. Nobody else stages files, and never two at once. The check of a result is done by somebody else (added on 2 January 2027).
- **Before the test:** ledger, plan and ideas, right before the start, so that the hashes in the run's record match the commit. For runs of the harness, the commit has to be finished before the harness checks for a quiet laptop. **After it:** ledger and results. Never during a timed run.
- **Order:** after a run, first `python -I tools\public_copy.py`. It writes the public copies of the run records and tables to `results\public\`, and the hashes of everything withheld to `results\withheld-sha256.txt`. Then stage files by name, run `python -I tools\check_public.py`, read the list of staged files, commit. With a single finding, there is no commit. `--accept` is only for harmless lines and needs a reason.
- **Pages and results** (added on 2 January 2027): a Git hook (`tools/hooks/pre-commit`, copied once to `.git\hooks\`) runs `check_public.py` and `check_claims.py` before every commit; the second compares the public pages with the sources listed in `tools\claims.toml`. For a new result, add a `[[claim]]` there or list its ledger row under `[[not_on_pages]]` with a reason, and renew what changed with `--checked ID --why TEXT`, one source file, ledger row or detail page at a time. `--checked` is only for somebody who has read both source and page, and after an important result a reader who did not write the pages still compares the sentences, because the script knows figures, not meaning. Left open on purpose: figures written as words, the meaning of sentences, and merges and cherry-picks, for which Git does not run the hook.
- **Readers:** everything that is committed is for a general audience: neutral, and without personal bias or personal details.
- **Message:** what changed and why. No amending, rebasing or forcing, because the order is the evidence.
- **Push:** right after every commit with `git push`, before the test starts, and never during a timed run.

## New ideas

**Rounds of new ideas run beside the measurements,** and not only when we are stuck (changed on 24 December). After **three tests in a row without a confirmed gain**, a new round starts in any case. Tests predicted to change nothing do not count towards the three. During timed runs, a round only reads and searches the web: counting in existing logs takes a local program, so it waits (see [Noise](#noise)).

- Whoever looks gets facts: hardware, calculated limits, measured results, and the ledger **without its "Likely reason" column**.
- They do not get our theories or favourites.
- Their ideas go into `IDEAS.md` under "New angles", each with a prediction.

## Before presenting any result

1. On the tuning prompts, one headline round chooses between the last candidates. It also shows whether `server-cpu` is faster than `server-default`.
2. **Final confirmation, on the held-out prompts:** three alternating headline rounds plus a baseline rerun, from the written commands only (about 4 hours, calculated with 1-3 minutes of cooling per run, as in the first session). The finalist also has to pass both quality checks: [reading the answers back](#reading-the-answers-back) and the [quality exam](#quality-exam).
3. **Variations, only for the finished winner:** thinking on, normal randomness (T6), and answers of up to 1,024 tokens. One change at a time, one round plus a baseline rerun each, published beside the headline as "one round, indicative only". **Exception: thinking on gets a second full comparison (C8, E048),** because a count on our five prompts confirmed that drafting then gets clearly more usable tokens (E044). Its rules are [above](#dflux-and-thinking-on-fixed-before-any-timing-e047-e048).
4. An independent check tries to **disprove** the result: wrong baseline, cached tokens, another model file, shorter answers, picked prompts, pauses, heat, quality loss.
5. If they disagree, the result is inconclusive.
6. **The figure for the end is the one from the held-out prompts, whatever it is,** always the median with its range, and together with the number of setups that were timed before. **The wording is fixed now** (25 December 2026, see [Noise](#noise)): "3x on these prompts" from 3.00x on, "at least 3x" only if the whole range lies above it. 2.9x is called 2.9x, and the target then counts as missed. **Which range:** `research\speedup_range.py` prints several, for other prompts, for other rounds and for both. The one with the lowest lower end counts, and it is the one that gets published (added on the same day, long before the final check).
7. **Before the held-out set is opened, a second one is drawn by the same rule,** because every change after the final check needs prompts that nobody has seen.

**Early results may be published before these steps, labelled as early results.** So far: from 5.6 to about 13.5 tok/s with our DFlash, 2.4x at the median of the 20 prompts, short answers, confirmed over three rounds, on a Core Ultra 7 155H with one 32 GB RAM stick. **Always say that this holds for short answers,** and add the gain in continuous writing: 2.1x with DFlash and 2.2x with DFlux, one round so far (E047). **Updated on 2 January 2027:** the final confirmation is done for the own build with DFlux (E150). So "3x on these prompts" and 3.11x may be claimed, always with the range (2.78-4.62x), the single RAM stick, answers of up to 256 tokens in continuous writing, and the laptop's mode "automatic" on a flat floor. Both quality checks are passed for this setup. **Still not to be claimed:** "at least 3x", and unchanged quality in general. **Never:** "the first" or "my own engine".

**Evidence that predictions came first:** every run must store the hash of `LEDGER.md` and `PLAN.md`, and every session must save both files in `results\raw\plans\`. Since the pause of the official session, there is also a git history: plan and predictions are committed before each test, the results after it. Since 24 December, 17:08, every commit is also pushed to GitHub, which records the time of each push itself. **Call this good evidence, never proof of the order:** the dates of commits can be changed, and a push only shows what existed by then.

**When a drafted answer is worded differently:** at the first token that differs, the plain setup is asked for its two likeliest tokens (`n_probs`). If they were almost equally likely, the difference is harmless. This comes on top of the ten questions, the reading back and the exam. It can explain a mistake, but never changes a verdict. The harness has been able to do this since the second merge (25 December).

## When to stop

- **Not at 3x.** When it is reached and verified, it is reported, and the rounds of new ideas go on. The target itself and all rules for proving it stay the same.
- **Only when three rounds of new angles in a row add no confirmed gain,** or when the project is ended deliberately. Then report the best verified result, everything that failed, and how many things were tried.

## What each result may be called

| Result | Wording |
|---|---|
| Rows 1-8, 10, 11, 17, 18, 20-22, 25, 26 and 28, with the identical model file | "Same model, now faster". Name any draft model, 8-bit cache, power mode or different build used. |
| Row 27, with the identical model file | "Same model, now faster", only if the quality check passes and you say that this build converts the 5- and 6-bit weights and the helper's 4-bit word table to 8-bit in memory |
| Row 9 | Total throughput, never "my chat got faster" |
| Rows 12 and 19 | Same model at a different precision |
| Rows 13 and 14 | A different model |
| Row 15, or any engine that needs a converted file | An engine comparison; does not count towards 3x |
| Rows 16 and 23 | Shorter waiting, not faster writing |
| Row 29 | Changes the answers. Report it separately, as time to a finished answer |
| E048, both sides with thinking on | "3x with thinking on" only under the four conditions [above](#dflux-and-thinking-on-fixed-before-any-timing-e047-e048), and always beside the main figure with thinking off |
| Idea N3, or anything else that accepts guesses the 9B did not choose | Changes the answers. Always report it separately |

**Opening the lid is not an optimization.** It ended the CPU clamp of 24 December and only restored normal conditions. Never count it toward 3x or quote it as a speedup. **Never call the clamp a fault of the laptop:** a lower power limit with a closed lid is probably intended, to limit heat. Never quote the 1.1-1.8 tok/s of the clamped run as a normal speed. Details: [LEDGER.md](LEDGER.md).

Never multiply gains across these groups. Calculated limits, smoke tests and other people's figures are not our results. Say "I couldn't find published numbers", never "first".

**Name the single RAM stick wherever a speed appears,** for example "on a Core Ultra 7 155H with one 32 GB RAM stick".

## Boundaries

- Write only inside the project folder. No system-wide installs.
- No BIOS, firmware-option, voltage, driver or security changes. **Do not disable or change Intel Dynamic Tuning or Lenovo's service.**
- Commits are pushed to this repository on GitHub. Nothing else is published, pushed or posted without explicit approval.
- **Never publish the text of the summary prompts** (`summary-2.txt` to `summary-4.txt`, `research\prompt-sources\spec-bench\`), even later: the copyright of the news articles is unclear. Check answers in the result files too, because they may repeat an article.
- **While tuning, never open result files that contain held-out answers,** and never the held-out prompts.
- **Only one engine at a time.** Whoever runs one holds `engines\IN-USE.txt`.
- **A blocked action** is logged as "blocked" and waits for explicit approval. Do not get it done another way.
- Downloaded code is untrusted: give it its own folder, check its hash, and read a patch before building it. Credit its author.
- **Allowed:** switching Windows to Best performance for row 4 and restoring Balanced afterwards, and downloading Qwen4-35B (30.9 GB) if MiniCPM5 proves fast here. Updated on 2 January 2027: it did (E054), and the download was made on 1 January.
