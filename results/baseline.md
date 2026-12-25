# Baseline: default llama.cpp on this laptop

**Final, 25 December 2026.** These are the two references of the [official session](official-session.md). Every speedup in it is a comparison with them. This page replaces the draft of 24 December, which rested on a single run in the night ([older runs](#runs-that-do-not-count-here)).

**In short:** default llama.cpp writes 5.4 tokens per second (tok/s) with Qwen3.5-9B on this laptop with **one RAM stick**. The processor alone writes about as fast, but reads long prompts at half the speed. A token is a word or a piece of a word.

## Result

Model file: `Qwen3.5-9B-Q4_K_M.gguf`. 20 prompts, each asked once per run. Answers of up to 256 tokens, with a pause of 5 seconds before each.

| Median of the 20 prompts, over all runs | Default (`server-default`), the official "before" | Processor only (`server-cpu`), the second reference |
|---|---|---|
| **Writing, tok/s** | **5.41** | **5.89** |
| Single runs, in the order of time | 5.64, 5.60, 5.09, 5.30 | 6.04, 5.88, 5.36 |
| Slowest and fastest single answer | 4.97 and 6.07 | 4.63 and 6.16 |
| Reading prompts of about 1,000 tokens, tok/s | 132 | 64 |
| Reading short prompts (37-136 tokens), tok/s | 73 | 59 |
| Wait for the first token: long prompts, short prompts | 7.5 s, 1.1 s | 15.7 s, 1.2 s |
| RAM of the program | 6,342 MiB | 8,172 MiB |
| Loading the model | 6 s | 4 s |

**Which one is faster at writing? Not decided.** Prompt by prompt, the processor was 5% faster at the median. That is within the noise: this test could only have confirmed a difference of 13% or more.

**The type of prompt hardly matters here,** because without a helper, every token takes about the same time:

| Type, four prompts each | Default: writing, tok/s (single answers) | Processor: writing, tok/s (single answers) | Default: reading, tok/s | Processor: reading, tok/s |
|---|---|---|---|---|
| Code | 5.39 (5.01-5.91) | 5.76 (4.68-6.15) | 66 | 55 |
| Factual | 5.38 (5.03-5.88) | 5.67 (4.63-6.15) | 77 | 60 |
| Summary | 5.62 (5.25-6.03) | 5.93 (5.31-6.05) | 132 | 63 |
| Creative | 5.45 (4.97-6.07) | 5.99 (4.67-6.16) | 66 | 59 |
| Reasoning | 5.40 (5.01-5.71) | 5.51 (4.67-6.11) | 82 | 64 |

**Share of the memory limit (calculated, not measured).** To write one token, the chip reads nearly the whole model, about 5.1 GB. At 5.41 tok/s, that makes 27.6 GB per second: 66% of the 41.6 that the RAM stick can deliver in theory, and about 80% of the 34 that it delivered in a test (E034 in the [ledger](../experiments/LEDGER.md), provisional).

## What "default" means here

- **llama.cpp picked the integrated Intel GPU by itself** (`Vulkan0`) and put all 33 layers on it. "Default" is therefore not "processor only", and switching the GPU on is not an optimization we can claim.
- It also chose 16 processor threads, batch sizes of 2048 and 512, and flash attention on.
- The test scripts fix these settings. They make the test fair and repeatable, not faster:

| Setting | Why |
|---|---|
| `-c 4096` | Room for 4,096 tokens. Otherwise llama.cpp aims for the model's 262,144 and shrinks that to fit the memory |
| `-np 1` | One chat at a time |
| `--no-cache-prompt --cache-ram 0` | Nothing is reused from earlier prompts, which would make reading look instant |
| `--seed 42`, plus temperature 0, repeat penalty 1.0 and at most 256 tokens in each request | The same answers every time. In all four runs, the default wrote the same 20 texts |
| **Thinking off**, set in the text of every prompt | Unless told otherwise, llama.cpp's server lets this model think before it answers. Here all tokens belong to the answer |
| `--host 127.0.0.1 --port 18080 --offline --no-ui -lv 4` | Local only, no downloads, no web page, detailed log |

`server-cpu` adds only `-dev none`, which means "no GPU".

## What makes these numbers uncertain

1. **Runs differ by up to 9%.** Against the first run, prompt by prompt, the second was 0.5% slower at the median, the third 8.9% and the last 5.7%. The likely reason was found only after the runs: Windows seems to have handed out the memory for the model in many small pieces ([details](official-session.md#round-3-was-slower)). So every new session needs its own baseline runs.
2. **Speed falls within an answer:** from 6.0 tok/s in the first quarter to 5.1 in the last (first run, default). What slows the warm laptop down is still being examined ([stops.md](../research/stops.md)).
3. **A pause of 5 seconds brings back the fast start.** So these speeds depend on the pauses and on the length of the answers. Equal pauses are fair between settings of similar speed. They favour a much faster one, because it finishes its answer within the fast start. The headline comparison will therefore write without pauses ([RULES.md](../experiments/RULES.md)).
4. **Not checked with llama.cpp's own test tool yet** (`bench-default` and `bench-cpu` in the harness).
5. Lenovo's own power mode is unknown, because it could not be read.

## Runs that do not count here

| Run | Harness says | Writing, tok/s | Why it does not count |
|---|---|---|---|
| `20261224T063845Z_server-default_63ed` | `ok` | 5.26 | Possibly disturbed by other programs, mostly Windows Defender |
| `20261224T070756Z_server-cpu_f670` | `failed` | | Disturbed at the start, then the charger was unplugged and the harness stopped it |
| `20261224T074014Z_server-default_370b` | `ok` | 4.95 | **A clean run, but with the old test scripts:** five prompts, five times each, always in the same order. It was the baseline in the draft of this page. Never compare it with the runs above |
| `20261224T081512Z_server-cpu_0c72` | **`ok`** | 1.1-1.9 | **Lid closed for most of the run,** which held the processor at about 0.4 GHz. Never quote it as this laptop's processor speed |
| `20261224T124938Z_server-default_5eeb` and `20261224T130206Z_server-default_4c6d` | `ok` | 6.11 and 6.10 | [First session](first-session.md): only the factual prompt, on the cool laptop |
| `20261224T190248Z_server-default_9f6e` | `failed` | | First try at the default's run in round 3. Stopped before its first measured answer, because the laptop was needed, and repeated in the night |

So on one day, the same default wrote between 4.95 and 6.11 tok/s, depending on the prompts, the pauses, the heat and the scripts. That is why only runs of the same session are compared.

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

The file names say "fault", because the cause was not known when they were written. Since then, the scripts check the lid during every run, and `python bench\clock_probe.py` checks the clock under load before every session.

## Conditions of the runs above

| | |
|---|---|
| Time (UTC-5) | Default: 24 December 2026, 09:47 and 12:44; 25 December, 01:03 and 02:32. Processor: 24 December, 11:05 and 13:36; 25 December, 02:04. Each run took 23-30 minutes |
| Laptop | Lenovo ThinkBook 16 G7 IML, Core Ultra 7 155H, 32 GB DDR5-5200 (one module, second slot empty) |
| Power | Charger connected, Windows plan and power mode "Balanced", lid open |
| Software | Windows 11 Pro 10.0.26300, GPU driver 32.0.101.8508, llama.cpp build 13683 (Vulkan), Python 3.12.10 |
| Model file | `Qwen3.5-9B-Q4_K_M.gguf`, SHA-256 `03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8` |
| Start of every run | Sensor TZS0 at 47-49 °C, TZS1 at 44.9 °C, processor under 5% busy |
| While writing | TZS1 at 55-56 °C and the chip at 18-19 W (default); 69-71 °C and 28 W (processor) |
| Free RAM before loading | 24,000-24,200 MiB on 24 December, 18,100-19,200 MiB on 25 December |
| Other programs | They used more than 5% of the processor during 1 of the 140 answers (processor, second run) |

## Exact commands

From the project folder. The session, with all five setups:

```powershell
python -B bench\watched_run.py results\official-session\others-1.csv python -B results\official-session\session.py 16
```

Only the two references, three times in turns, with one more run of the default at the end:

```powershell
python -B bench\clock_probe.py
python -B bench\bench.py run server-default server-cpu --rounds 3 --rerun-first
```

The harness started this engine for `server-default`:

```text
engines\llama.cpp-b13683-vulkan\llama-server.exe -m models/gguf/Qwen3.5-9B-Q4_K_M.gguf -c 4096 -np 1 --host 127.0.0.1 --port 18080 --seed 42 --no-cache-prompt --cache-ram 0 --offline --no-ui -lv 4
```

## Files

| Run | Default | Processor |
|---|---|---|
| Round 1 | [`20261224T144724Z_server-default_7ea8`](public/raw/20261224T144724Z_server-default_7ea8.json) | [`20261224T160525Z_server-cpu_1c1d`](public/raw/20261224T160525Z_server-cpu_1c1d.json) |
| Round 2 | [`20261224T174406Z_server-default_f82b`](public/raw/20261224T174406Z_server-default_f82b.json) | [`20261224T183656Z_server-cpu_be40`](public/raw/20261224T183656Z_server-cpu_be40.json) |
| Round 3 | [`20261225T060327Z_server-default_5bd4`](public/raw/20261225T060327Z_server-default_5bd4.json) | [`20261225T070452Z_server-cpu_fdb1`](public/raw/20261225T070452Z_server-cpu_fdb1.json) |
| At the end | [`20261225T073243Z_server-default_a075`](public/raw/20261225T073243Z_server-default_a075.json) | |

- The links lead to cleaned copies of the records ([what is left out](../README.md#what-is-in-this-repository)). The engine's logs and the answers have the same names in `raw\`.
- All setups in tables: [all-runs.md](official-session/all-runs.md). Every prompt of every run: [summary-standard-2.csv](public/summary-standard-2.csv).
- Runs that must not be quoted: [EXCLUDED_RUNS.md](raw/EXCLUDED_RUNS.md). The older runs are in [summary.csv](summary.csv).
