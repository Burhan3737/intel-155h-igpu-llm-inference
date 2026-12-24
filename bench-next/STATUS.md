# bench-next status

Working file. Delete it when `bench-next\` replaces `bench\`.

**Where things are:** `bench\` is the version of the official session, merged on 2026-12-24. It stays unchanged until that session is over, because all its rounds have to use the same harness. `bench-old\` is the version before it. It holds the only copy of the code behind the first four real runs, so never delete it. This folder is the next version.

## Second merge

**Everything is written, and all 213 tests pass** (24 December 2026, 14:45). What still needs a real engine is listed in `ENGINE-CHECKS.md`.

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

## From the end of the session to the first timed DFlux run

The shortest safe way. Whoever may run the 9B does steps 4 to 6, 8 and 9. All times are estimates.

| # | Step | Time |
|---|---|---|
| 0 | It is confirmed that the session is over and that none of its runs has to be repeated: after the merge, nothing can be added to it. The predictions for DFlux are in `LEDGER.md`, and `engines\IN-USE.txt` is gone | |
| 1 | In `bench-next\`: `compare` and `report.py` with the last records of the session, against `bench\`. The rest was done on 24 December: everything compiles, `bench.py list` works, and all tests pass. If the code changes again, all tests have to run again | 1 min |
| 2 | Tiny model, holding the lock: `run smoke-server-default smoke-server-draft`, then the check "A run that somebody stops" in `ENGINE-CHECKS.md` | 4 min |
| 3 | Merge: copy everything except this file over `bench\`, compare the hashes, run the tests there, then step 9 (a) | 5 min |
| 4 | 9B: `clock_probe.py`, then `bench.py check` | 3 min |
| 5 | 9B: `quality server-igpu-dflux --cooldown-limit 15`. The reference already exists. If DFlux fails, it is not timed. Then step 9 (b) | 5 min |
| 6 | 9B: `run server-default server-igpu-dflux server-igpu-dflash`. DFlux comes second, so its first speed is there after 40 minutes | 55 min |
| 6b | 9B: record DFlux's rounds for E049-E052, **only if DFlux passed step 5 and was faster than our DFlash in step 6;** otherwise after step 8. In the project folder: `python -I -B research\record_rounds.py record`, then the same with `evaluate`. It takes the engine lock itself and needs 11,500 MiB of free RAM, 13,500 for its last part. It times nothing, so it needs no cool laptop | 20-30 min |
| 7 | Tiny model: the check of `headline` and `ties` in `ENGINE-CHECKS.md` | 12 min |
| 8 | 9B: `headline server-default server-igpu-dflash server-igpu-dflux --rerun-first`, one round | About 2 h 20 min |
| 9 | 9B: read the headline texts back, the first of the two quality checks. Each command starts with `python -I -B research\read_back.py`, in the project folder. (a) After step 3: `check --work DIR` tests the script without an engine; DIR is a folder for temporary files. (b) After step 5: `trial` has to find 20 wrong tokens that it puts into three answers from round 1. (c) After step 8: `count` and the names of its four runs, as in `results\raw\` but without `.json` | (a) seconds, (b) 2 min, (c) 20-30 min |

**So the first speed of DFlux is there about 1 hour after the session, and the headline round is finished after just under 4 hours, or about 4 and a half with step 6b.** Reading its texts back takes about half an hour more.

- **Step 9 gives a verdict on our DFlash and on DFlux:** PASSED, FAILED, OPEN or NOT VALID. OPEN means that the exam decides. The rules are in E047, the results in `results\read-back\`. If (a) or (b) fails, do not count. Parts (b) and (c) take the engine lock themselves and need 9 GB of free RAM. Nothing timed may run beside any of the three.
- **So far, only part (a) of `read_back.py` has run.** It passed on 24 December, with the harness in `bench\` and with this one. Part (b) is its first run with the real engine. It comes early, so that a fault shows up hours before the texts are there.
- **After the headline with thinking on (E048),** do only (c), with the names of its three runs. That takes 20-30 minutes, too.
- **One round is "indicative only".** If rounds 2 and 3 of step 6 are to follow later in the same session, do step 7 before step 3. A fault found there would change the harness, and then nothing can be added any more.
- **E035 and the repeat of E034 need a quiet laptop.** By `IDEAS.md`, they come after the DFlux run, so after step 6. Nothing may run beside them, and neither may the tests of steps 1 and 3 run beside anything timed.
- **Can wait until after the DFlux run:** all other checks in `ENGINE-CHECKS.md`. Two have a deadline: thinking on with the tiny model comes before the first comparison with thinking on, and the exam with the tiny model before the final confirmation. The untried flags, the chat modes, `llama-bench`, the OpenVINO and SYCL builds, OpenVINO's own server and closing the real lid have none. Our own build can wait, too: before its first run in the harness, E038 has to pass. Then it needs two short checks with the tiny model, see `ENGINE-CHECKS.md`.
