# Benchmark harness

Measures llama.cpp on this laptop through `llama-bench` and `llama-server`. Python 3.11 or newer, no packages to install. Run everything from the project root.

## Commands

```powershell
python bench\test_bench.py                 # checks the harness itself, a second
python bench\bench.py list                 # the runs defined in config.toml
python bench\bench.py check                # machine state, engine version, model hashes; no inference

python bench\bench.py run server-default                              # one run
python bench\bench.py run server-default server-cpu-dflash --rounds 3 # A B A B A B, a new process each time
python bench\bench.py sustain server-default --minutes 10             # continuous load, shows throttling
```

`--cooldown 120` changes the pause between runs. Ctrl+C stops the engine and records the run as failed.

Before a real session: plug in, close other apps, keep the same power mode, and follow the protocol in `research/engines-and-optimizations.md`.

## What "default" means

- `server-default` and `bench-default` use no tuning flags. **This Vulkan build then uses the integrated GPU, not the CPU.** `server-cpu` and `bench-cpu` add `-dev none`.
- For every `llama-server` run the harness also sets context, one slot, seed, temperature 0, no prompt cache, no web page and more detailed logging. These are the same before and after.

## Where results go

| Path | Content |
|---|---|
| `results/raw/<run id>.json` | Everything about one run: command, conditions, every repetition, statistics, warnings |
| `results/raw/<run id>.engine.log` | The engine's own log |
| `results/raw/<run id>.responses.jsonl` | `llama-server`'s final message for each request |
| `results/raw/<run id>.stdout.jsonl` | `llama-bench` output |
| `results/summary.csv` | One row per prompt or test, always appended |
| `results/smoke/` | Same layout for smoke tests. **Never quote these.** |

- Files are never overwritten. Failed runs get a JSON file and a row with `status=failed` and no speeds.
- Each JSON holds the SHA-256 of its raw files, the model and the harness code.
- The project path, user profile, user name, computer name and public keys are replaced by tags such as `<project>`. Nothing else in the raw output is changed. Look through the files before publishing anyway.

## What the figures mean

| Figure | Source |
|---|---|
| `prompt_tps`, `gen_tps` | The engine's own timings. For `llama-server`, generation speed is tokens after the first divided by the time they took. |
| `ttft_ms` | Client side: from sending the request to the first text. Not available from `llama-bench`. |
| `peak_working_set_mib` | Windows' peak for the engine process. Includes model pages mapped from disk. |
| `peak_commit_mib` | Peak private memory of the process |
| `available_ram_drop_mib` | Free RAM before the start minus the lowest value seen. Fairest for comparing CPU and GPU runs, but other programs affect it. |
| `draft_acceptance` | Accepted / drafted tokens over the measured repetitions. Only for speculative decoding. |
| `model_buffers_mib` (JSON) | Where the weights were placed: `Vulkan0` is the GPU, `CPU_Mapped` and `CPU_REPACK` are the CPU. Trust this over the engine's "offloaded N/N layers to GPU" line, which also appears in CPU-only runs. |
| `sustained_*` | Median generation speed in the first and last minute |

Statistics are median, min, max and sample standard deviation over the measured repetitions; the warmup is saved but not counted.

## When a run fails on purpose

- not on AC power, at the start or at any point during the run
- model hash, engine version or chat template differs from what is expected
- any prompt token came from a cache
- `gen_tps` differs from the speed the server printed in its log by more than 1%
- `llama-bench` samples do not match its reported average
- the port is taken, or is answered by a process the harness did not start

Warnings, which do not stop a run: battery saver, CPU over 15% busy beforehand, little free RAM, very short answers, client-side speed more than 5% off, or speculation requested but not used.

## Adding things

- **A run:** add `[runs.<name>]` to `config.toml`. `args` go to the engine unchanged. Do not sweep several values in one `llama-bench` run.
- **Speculative decoding:** set `draft_model` to a name under `[models]` and put the `--spec-*` flags in `args`. Works with `llama-server` only.
- **A model:** add `[models.<name>]` with its path, SHA-256 and chat format.
- **Another engine:** subclass `Engine` in `bench.py`, register it in `ENGINES`, and add an `[engines.<key>]` section.

## Limits

- Output can differ between settings even at temperature 0, so compare the saved answers as well as the speeds.
- Thinking is off in the configured prompts. Every prompt starts with a short request number, identical in all configurations, so that no two requests are the same.
- Thermal zone names are the firmware's own; which part of the laptop each one measures is unknown.
- While a benchmark runs, Windows is asked not to sleep. This ends with the program and changes no setting.
