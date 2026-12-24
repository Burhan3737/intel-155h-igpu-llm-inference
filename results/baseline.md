# Baseline: default llama.cpp on this laptop

**DRAFT, 24 December 2026, 08:36. Not ready to publish.** One of two configurations has a clean run. The other one was spoiled by a closed lid ([details](#the-power-limit-with-a-closed-lid)) and has to be measured again ([next steps](#what-remains)).

## Result so far

Model: Qwen3.5-9B, compressed to 4-5 bits per number (`Q4_K_M`). Speed is in tokens per second (tok/s); a token is a piece of a word.

**The official "before" is `server-default`: llama.cpp as downloaded, without tuning. It wrote 4.95 tok/s** (median of 25 answers, range 4.23-5.67): about 5.7 on the cool laptop, about 4.3 once it was warm.

| Prompt | Minutes into the run | Prompt tokens | Reading the prompt, tok/s | Writing the answer, tok/s | Wait for the first token, s |
|---|---|---|---|---|---|
| Code | 1-5 | 110 | 92.3 (80.3-94.2) | 5.66 (5.49-5.67) | 1.19 (1.17-1.37) |
| Factual | 6-10 | 87 | 73.1 (66.4-76.8) | 5.38 (5.12-5.65) | 1.19 (1.14-1.31) |
| Summary | 11-16 | 940 | 132.5 (129.8-132.9) | 4.95 (4.76-5.12) | 7.10 (7.08-7.25) |
| Creative | 17-22 | 71 | 63.4 (47.7-63.6) | 4.39 (4.38-4.46) | 1.12 (1.12-1.49) |
| Reasoning | 24-29 | 121 | 95.3 (88.6-103.1) | 4.29 (4.23-4.31) | 1.27 (1.17-1.37) |

- Each cell: median (lowest-highest) of 5 answers, after one discarded warm-up. Answers stop at 256 tokens; the summaries ended by themselves at 192-245.
- **Do not conclude that creative prompts are slower than code.** The prompts always ran in this order while the laptop warmed up.
- **Memory:** free RAM fell by 6,246 MiB while the server ran. The process used at most 6,200 MiB, loading included. This is one value per run, because one process serves all prompts.

| Configuration | Role | State |
|---|---|---|
| `server-default` | Official "before" (decided before any result was known) | One clean run |
| `server-cpu` | Second reference, processor only | **No valid run yet** |
| `bench-default`, `bench-cpu` | Cross-check with llama.cpp's own test tool | Not run yet |

**Share of the memory limit (derived, not measured).** To write one token, the chip reads nearly the whole model, about 5.1 GB. The laptop's memory can deliver at most 41.6 GB/s in theory.

| Period | Writing speed | x 5.1 GB per token | Share of 41.6 GB/s |
|---|---|---|---|
| Code prompts, minutes 1-5 | 5.66 | 28.9 GB/s | 69% |
| All 25 answers | 4.95 | 25.2 GB/s | 61% |
| Last 10 answers, from minute 17 | 4.34 | 22.2 GB/s | 53% |

## What "default" means here

- **llama.cpp picked the integrated Intel GPU by itself** (`Vulkan0`) and put all 33 layers on it. "Default" is therefore not "processor only", and switching the GPU on is not an optimization we can claim.
- It also chose 16 processor threads, batch sizes of 2048 and 512, and flash attention on.
- The test scripts fix these settings. They make the test fair and repeatable, not faster:

| Setting | Why |
|---|---|
| `-c 4096` | Room for 4,096 tokens. Otherwise llama.cpp aims for the model's 262,144 and shrinks that to fit the memory |
| `-np 1` | One chat at a time |
| `--no-cache-prompt --cache-ram 0` | Nothing is reused from earlier prompts, which would make reading look instant |
| `--seed 42`, plus temperature 0, repeat penalty 1.0 and at most 256 tokens in each request | The same answers every time |
| **Thinking off**, set in the text of every prompt | Unless told otherwise, llama.cpp's server lets this model think before it answers. Here all tokens belong to the answer |
| `--host 127.0.0.1 --port 18080 --offline --no-ui -lv 4` | Local only, no downloads, no web page, detailed log |

`server-cpu` adds only `-dev none`, which means "no GPU".

## What makes these numbers uncertain

1. **Speed falls as the laptop warms up.** The link with the temperature sensors is strong, but time and heat rise together, so heat is not proven to be the cause.
2. **Speed also falls within an answer, but only on the warm laptop.** In the first 6 minutes it stayed flat at 5.6-5.7. Late in the run, the first 100 tokens (about 19 s) averaged 5.1-5.4 and the rest about 3.9. A typical answer lost about a quarter.
3. **A pause of 5 seconds brings back the fast start.** The scripts pause that long before every measured answer, so the medians depend on pauses, answer length and prompt order. Equal pauses are fair between settings of similar speed. They favour a much faster one, because it finishes its whole answer within the fast start. The headline comparison will therefore write without pauses (`experiments\RULES.md`).
4. **One clean run is not enough.** The excluded first run differed by up to 18% per prompt type, **and it was the faster one: 5.26 against 4.95 tok/s.** Leaving it out makes any later gain look bigger. The disturbance does not explain its speed: its 18 answers with at most 5% load from other programs had a median of 5.21.
5. **The default was faster in a later test:** 6.10-6.11 tok/s in two runs with the factual prompt on the cool laptop, against 5.12-5.65 in the clean run ([first session](first-session.md)). This time the lid was certainly open and no other work was running; which of this matters is unknown. **So expect the figures on this page to rise when the baseline is measured again.**
6. Windows had not been restarted for 13 days. Lenovo's own power mode is unknown, because it could not be read.

## Runs that do not count

**`20261224T081512Z_server-cpu_0c72` is marked `ok` in `summary.csv`, but it is not valid.** The lid was closed for most of it, and that held the processor at about 0.4 GHz. Never quote its 1.1-1.9 tok/s as this laptop's processor speed.

| Run | Harness says | Why it does not count |
|---|---|---|
| `20261224T063845Z_server-default_63ed` | `ok` | Possibly disturbed by other programs, mostly Windows Defender. **It was faster than the clean run** |
| `20261224T070756Z_server-cpu_f670` | `failed` | Disturbed at the start, then the charger was unplugged and the harness stopped it |
| `20261224T081512Z_server-cpu_0c72` | **`ok`** | **Lid closed for most of the run.** Its medians mix two very different machine states |

Writing speed in the two `server-default` runs, tok/s:

| Run | Code | Factual | Summary | Creative | Reasoning | All |
|---|---|---|---|---|---|---|
| First (does not count) | 5.52 | 4.94 | 5.13 | 5.36 | 5.26 | 5.26 |
| Clean (official) | 5.66 | 5.38 | 4.95 | 4.39 | 4.29 | 4.95 |

For orientation only, not a result: before the lid was closed, `server-cpu` wrote 6.1-6.2 tok/s on the cool laptop, so it was faster than the default (about 5.7). Once hot, it fell to 3.0-4.4.

## The power limit with a closed lid

**With the lid closed, this laptop holds the whole chip at about 8 W. The default limit is 28 W.** This is probably intended, to limit heat, so it is not a defect. But every speed measured that way is useless here.

**How we know that the lid is the cause**

- **Opening it ended the limit.** Under load, the chip went from 8 to 26-32 W within about two seconds, and the GPU clock from about 200 to 1,950 MHz (log `raw/20261224_processor-fault_lid.txt`, part 4; withheld, see `withheld-sha256.txt`).
- **With the lid open, a check under load passed:** P cores at 3,740 MHz, the chip at 41 W, although Windows counted the laptop as unattended ([details](first-session.md)).
- **Windows logged the same event at every change** (UserModePowerService, event 12): when the lid was opened, and also at three moments during the `server-cpu` run. At those three moments the limit came, went and came back. That the lid was closed, opened and closed again then is inferred: nobody logged it.
- **Neither the charger nor an unattended laptop explains it.** Windows logged no charger event at any of these times. With the lid closed, a simulated mouse move made Windows count somebody as present, and the 8 W stayed (same log, part 3).

**What it looks like**

- Every core falls to about 0.4 GHz as soon as it has work. Normal is about 1.5 GHz or more on the fast cores (P cores). Between answers the clock looks normal, so **only a reading under load counts.**
- The chip used 8.0 W (median) and at most 8.9 W, whether the processor was 5% or 60% busy ([log](raw/20261224_processor-fault_power.csv), 95 seconds).
- The GPU was held back too: 100-650 MHz instead of 2,250 while the processor was busy. Intel's graphics library named electrical power as the reason, never heat ([log](raw/20261224_processor-fault_gpu-limits.csv), one hour). **So GPU runs with a closed lid are not valid either.**
- It was not heat: three checks after 2-10 minutes without a benchmark, at 57 °C or less, still showed it ([readings](raw/20261224_processor-fault_probes.txt)).

The file names say "fault", because the cause was not known when they were written.

## What remains

1. **Keep the lid open during every run,** also overnight.
2. **Check under load before every session:** run `python bench\clock_probe.py`. It takes under a minute. `not clamped` means go on; `CLAMPED` means stop.
3. **Merge the new test scripts first.** They are prepared in `bench-next\`. They take the prompt types in turns, so **never compare their results with the clean run above.**
4. **Next session: three alternating rounds** of `server-default`, `server-cpu` and `server-igpu-dflash` (on the GPU, with the small helper model DFlash guessing ahead). Each run asks 20 prompts once. The three `server-default` runs replace the single clean run as the baseline and show how much identical runs differ.
5. **Start every run from the same state:** lid open, charger connected, processor under 5% busy, sensor TZS0 at most 52 °C and TZS1 at most 45 °C. In the first session that took 1-3 minutes after each run; in the night, with the lid closed, 10-12 minutes. The new scripts wait for the temperatures by themselves and are built to reject runs with a throttled processor.
6. **Repeat a run** if other programs averaged more than 5% of the processor during a measured answer (`cpu_other_pct` in the log that `watched_run.py` writes). This rule was fixed before any result was known.
7. **Still open after that:** the cross-check with llama.cpp's own test tool (`bench-default`, `bench-cpu`).
8. Replace the tables here, keep the old runs listed with their reasons, and remove the draft notice.

## Conditions of the clean run

| | |
|---|---|
| Time | 24 December 2026, 02:40-03:09 local time |
| Laptop | Lenovo ThinkBook 16 G7 IML, Core Ultra 7 155H, 32 GB DDR5-5200 (one module) |
| Power | Charger connected, battery 97%, battery saver off, Windows plan and power mode "Balanced" |
| Software | Windows 11 Pro 10.0.26300, GPU driver 32.0.101.8508, llama.cpp build 13683 (Vulkan), Python 3.12.10 |
| Model file | `Qwen3.5-9B-Q4_K_M.gguf`, SHA-256 `03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8` |
| Temperature (sensors TZS0 / TZS1) | About 54 / 44 °C before the harness checked the model file, 63 / 45 °C at the first request, 78 / 62 °C at the end |
| Free RAM before loading | 24,347 MiB |
| Other programs | About 1% of the processor on average, at most 4.5% during any measured answer; no Defender scan |
| Processor clock | Normal throughout |
| Lid | Not logged. Open, judging by the normal clock |

## Exact commands

All from the project folder. The clean run was started with the old scripts:

```powershell
python bench\bench.py run server-default --rounds 1
```

These scripts are now kept in `bench-old\`. They look for their settings in a folder called `bench`, so they do not run from there.

For the next session, after the merge. The option for the 20 prompts is still being built; `bench\README.md` will name it. `watched_run.py` logs what other programs use, and each log needs a new file name.

```powershell
python bench\clock_probe.py
python bench\watched_run.py results\raw\session-1.background.csv python bench\bench.py run server-default server-cpu server-igpu-dflash --rounds 3
```

The harness started this engine for the clean run:

```text
engines\llama.cpp-b13683-vulkan\llama-server.exe -m models/gguf/Qwen3.5-9B-Q4_K_M.gguf -c 4096 -np 1 --host 127.0.0.1 --port 18080 --seed 42 --no-cache-prompt --cache-ram 0 --offline --no-ui -lv 4
```

## Raw files

- Clean run: [all measurements](raw/20261224T074014Z_server-default_370b.json), [engine log](raw/20261224T074014Z_server-default_370b.engine.log), [answers](raw/20261224T074014Z_server-default_370b.responses.jsonl), [load from other programs](raw/20261224T074014Z_server-default_370b.background.csv)
- All runs in one table: [summary.csv](summary.csv). Read it together with [EXCLUDED_RUNS.md](raw/EXCLUDED_RUNS.md).
- Known flaw of the old scripts: for `server-cpu`, `model_buffers_mib` in the JSON file shows only the largest of many memory blocks (1,341 MiB), not their sum (2,790 MiB). No speed or RAM figure is affected.
