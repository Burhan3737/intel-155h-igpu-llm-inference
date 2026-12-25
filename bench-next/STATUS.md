# bench-next status

Working file. Delete it when `bench-next\` replaces `bench\`.

**Where things are:** `bench\` is the version of the official session, merged on 2026-12-24. It stays unchanged until that session is over, because all its rounds have to use the same harness. `bench-old\` is the version before it. It holds the only copy of the code behind the first four real runs, so never delete it. This folder is the next version.

## Second merge

**Everything is written, and the open checks with the real engine and the tiny model have passed** (24 December 2026, 21:14, step 1 below). What still needs a real engine is listed in `ENGINE-CHECKS.md`.

**All 221 tests pass** (24 December, 22:24, two at a time at low priority while the laptop was in use), with the changes after an independent review (points 12 to 15 below). Before that, one test had failed in the full run at 19:23, and the same one and another at 19:33. The harness was not at fault: these tests relied on the stand-in engine keeping its speed, and on a busy laptop it falls behind. 19 tests have been changed since, and two more only in the speed of the stand-in engine. They judge by the times and tokens in the records, or the stand-in writes so slowly that a delay does no harm. Two checks were made of this:

- **With random delays of 200 to 300 ms,** all 71 tests of whole runs pass. Before the change, 7 of them failed.
- **None of these 21 tests has become blind:** 44 faults were planted in the harness, one at a time and at least one per test. All were found.

The 73 tests of the driver (`results\phase-1\test_session.py`) passed with this version, too (22:43).

With the real records of rounds 1 and 2, `compare` gave the same speeds, speedups and verdicts as `bench\` in all 22 possible comparisons, and `results\official-session\report.py` printed the same text with both versions. Every name that other scripts of the project use from the harness still exists.

What the tests and the real records showed, all corrected:

- One test expected weights to need the same room in memory as in their file. That is wrong for llama.cpp's OpenVINO build, which turns some of them into 8-bit ones.
- `gpu_mhz` was `1950` or `1950.0`, depending on the number of readings. Now it always has one decimal place.
- `report.py` hands `compare.ledger()` the result of the ten questions in its old form, which the new version no longer accepted.
- If the baseline ran only once, the report showed 0.0% noise. Now it shows `?`.
- One run of the official session was stopped by ending the engine, and its record only says that the connection was lost. Now the exit code shows that somebody ended it, so in the final confirmation such a run blocks the comparison.

New compared with `bench\`:

1. `headline` (writing without pauses), `ties` (the check for near-equal choices) and the variations `+thinking`, `+random` and `+long`.
2. On the held-out prompts, a run that was stopped by hand blocks the comparison.
3. OpenVINO's own server (row 15): `ovms-gpu`, with 8-bit chat memory, with MTP and with DFlash.
4. Our own engine build (row 11), with the rules for what may be credited to a change in it. Its folder `engines\llama.cpp-b13683-own` exists since 24 December, 14:34.
5. `server-igpu-dflash-n11`, the prompt set `code-reasoning` and `server-igpu-dflash-no-mmvq`.
6. `compare` shows tokens per drafting round, differences in chat memory, and a warning if two engines counted different prompt lengths.
7. The exam for the final confirmation: 48 short questions of our own (`exam.toml`, `exam.py`, command `exam`). Every report of `compare` shows its verdict. After a narrow fail, exactly 2 more wrong answers than `server-cpu`, one second exam decides (`--second`). Its questions, `exam-2.toml`, are not written yet; `README.md` says who does that, and how. Every wrong answer gets the near-tie check by itself.
8. The main comparison for our own build: `to_beat` in `config.toml` names the best setup without the change, and only a gain over that one counts.
9. Runs for patch 0003 (`passes-own-state`, `server-own-dflash-state`), for the engine's log of single steps (`server-dflash-log`), and `smoke-server-own`, which shows with the tiny model whether the log confirms a switch.
10. **The helper DFlux** (`server-igpu-dflux`, row 5). Every report about a drafted run now names the helper, its makers and its licence (`helper` in `config.toml`).
11. **Thinking on as a second full comparison,** for `server-default` and `server-igpu-dflash`: all 20 prompts, up to 4,096 tokens, also with `headline`. New figures: the time to the finished answer, and the tokens of thinking and of the answer. Answers that reach the limit do not count. `compare` refuses a pair in which only one side thinks. The main figure with thinking off stands at the top and beside every verdict, or a warning that it is missing. Before, `+thinking` asked only five prompts and stopped at 256 tokens, long before any answer began. Because of the new columns, `summary-standard-3.csv` begins with the first run after the merge. The official session writes to `summary-standard-2.csv`.
12. **A helper that makes no guesses fails the run,** in every mode. Before, that was only a warning, and the ten questions did not even give that. A run with DFlux could then have shown the speed of the plain 9B under its name.
13. **Both sides of a headline comparison get the same time.** With thinking on, that is at least 160 minutes instead of 25 (`headline_minutes` in the line `thinking` of `config.toml`). `compare` refuses runs with different times, a session does not take them, and it says so if one side was still measured over 10% longer.
14. **`compare` lists every warning of the compared runs.** Before, they stood only in the records and on the screen.
15. **`engine_checks.py`** runs six checks that only need the tiny model, one after the other, with a fixed end.

## From now to the results of E047 and E048

Whoever may run the 9B does steps 4 to 7. All times are estimates.

| # | Step | Time |
|---|---|---|
| 1 | **Done on 24 December, 21:00 to 21:14: `engine_checks.py` with the tiny model.** All six checks passed without findings: a run with a helper, `headline`, a run that somebody stops, thinking on, `ties` and the exam (checks 10 to 15 in `ENGINE-CHECKS.md`). Repeat it only if the code of the harness changes before the merge | took 14 min |
| 2 | It is confirmed that the session is over and that none of its runs has to be repeated: after the merge, nothing can be added to it. `engines\IN-USE.txt` is gone. Then, in `bench-next\`: `compare` and `report.py` with the last records of the session, against `bench\`. If the code has changed since the last full test, all tests run again | 1 min, or 10 |
| 3 | Merge: copy everything except this file over `bench\`, compare the hashes, run the tests there, also `python -B results\phase-1\test_session.py NightList Night`. Then `python -I -B research\read_back.py check --work DIR`, which tests that script without an engine; DIR is a folder for temporary files | 10 min |
| 4 | 9B: `clock_probe.py`, then `bench.py check`. **`check` returns 1 because the optional `main-q4-0` is missing, so never put `&&` after it** | 3 min |
| 5 | **First night, E047** and what prepares E048, with the driver of Phase 1. In this order: the ten questions for DFlux, a trial of reading back, the first speed of DFlux, the recording for E049-E052, the headline round **with `server-cpu`** (about 3 hours), reading its texts back, the count for E048, E038 | 7 h 40 min |
| 6 | Decide about the token limit and the time for E048, by the rule in `RULES.md`. The driver works out both and refuses to begin until they are set | 5 min |
| 7 | **Second night, E048:** `headline` with thinking on, then reading back. It needs a night of its own | 9 to 10 h and a half, more if step 6 raises the time |

**Commands, start times, conditions and what each block does: `results\e047-e048\plan.md`.** The driver starts one run after the other, repeats a baseline that failed before it goes on, records what other programs do, repeats disturbed runs, and times nothing from 03:30 to 04:20, when Windows may scan for viruses.

- **If the laptop is free for only an hour by day:** the names `questions trial short` at the end of the command of step 5 give the first speed of DFlux after about 50 minutes, and `count` takes an hour. The night then does the rest.
- **Reading back gives a verdict on our DFlash and on DFlux:** PASSED, FAILED, OPEN or NOT VALID. OPEN means that the exam decides. The rules are in E047, the results in `results\read-back\`. If the trial fails, the driver leaves the reading out.
- **So far, only `read_back.py check` has run.** It passed on 24 December, with the harness in `bench\` and with this one. The trial is its first run with the real engine, so it comes early in the night.
- **E035 and the repeat of E034 need a quiet laptop.** By `IDEAS.md`, they come after the first timed run of DFlux, so after step 5. Nothing may run beside them, and neither may the tests of steps 2 and 3 run beside anything timed.
- **Can wait until after the DFlux run:** everything that is still open in `ENGINE-CHECKS.md` and not part of the two nights. The untried flags, the chat modes, `llama-bench`, the OpenVINO and SYCL builds, OpenVINO's own server and closing the real lid have no deadline. Our own build can wait, too: before its first run in the harness, E038 has to pass. Then it needs two short checks with the tiny model, see `ENGINE-CHECKS.md`.
