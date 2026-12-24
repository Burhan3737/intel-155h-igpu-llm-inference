# Benchmark harness

Measures llama.cpp on this laptop through `llama-server` and `llama-bench`. Python 3.12 or newer, no packages to install. Run everything from the project root, on charger power and with the lid open.

## Commands

```powershell
python bench\bench.py list                  # every configuration by table row, with its flags and what is missing
python bench\bench.py check                 # machine state, engine versions, model hashes; no inference
python bench\clock_probe.py                 # is the processor held at 0.4 GHz? One short answer, under a minute
python bench\gpu_sensors.py 60              # GPU clock, its limits and chip power, once a second

python bench\bench.py run server-default                                       # one run
python bench\bench.py run server-gpu server-igpu-dflash --rounds 3 --rerun-first   # A B A B A B A
python bench\bench.py compare server-gpu server-igpu-dflash                    # medians, ranges, speedup, verdict

python bench\bench.py quality server-cpu --reference                           # once per model file: asked twice on the CPU
python bench\bench.py quality server-igpu-dflash                               # 10 questions, graded against that reference

python bench\watched_run.py <new log.csv> python bench\bench.py run server-cpu # also logs what other programs use
python bench\test_bench.py                                                     # checks the harness; no engine, a few minutes
```

| Option | Effect |
|---|---|
| `--set NAME` | Another prompt set: `five` (our own prompts, twice each) to scan drafting settings, `short` for quick scans, `long` |
| `--final` | Uses the held-out prompts. Only to confirm a finished choice, never while tuning |
| `--smoke` | Uses the tiny model, to see whether the engine accepts the flags. Not a result |
| `--session ID` | Adds the runs to an earlier session, to repeat a failed run or to go on after a break. Refused if the harness or the settings have changed since |
| `--cooldown-limit S` | Longest wait for a cool and quiet laptop, in seconds |
| `--against RUN_ID` | Judges quality by a reference of another model file |

**Written, but switched off until their tests are done:** `headline` (writing without pauses, the figure by which a finished setup is judged), `ties A B` (was the plain setup nearly undecided where a drafted answer first differs?), and variations such as `server-default+thinking`.

Ctrl+C stops the engine and records the run as failed.

**Time (calculated from the runs of 24 December):** a run of `server-default` takes about 20 to 25 minutes, plus 1 to 3 minutes of cooling.

## What is measured

| Mode | Used for | Reports |
|---|---|---|
| `standard` | Most rows | Writing speed, reading speed and time to the first token: per prompt, per type, for our own and the public prompts, and for all |
| `chat` | Row 16 | Wait before each answer in a chat of six turns with a fixed system prompt; caching off, on, or restored from disk |
| `parallel` | Row 9 | All chats together and each chat, as separate figures |
| `load` | Row 23 | Seconds until the engine is ready, and until the first token |
| `answer` | Row 29 | Seconds until the answer is finished, thinking included |

- **Prompts:** the set `standard` has 20, four per type, each asked once per run. One per type is our own (`code`), three come from the public set Spec-Bench (`code-2` to `code-4`). The two groups are also reported separately, because the draft's developers test on some of the public ones. Every prompt counts once in a median.
- **Order:** the types take turns, always in the same order. So a laptop that slows down does not only hurt the last type.
- **Warm-up:** every run starts a new server and sends the same requests first. It reads every prompt once and writes one full answer per type, so that the engine has compiled its code for all lengths before anything counts. This also avoids a llama.cpp bug (#34210): with MTP drafting, the first answer after a start differs from all later ones.
- **Pauses:** 5 seconds before every measured request, the same for every configuration, because a pause brings back the fast start of an answer. Each repetition records its own (`idle_before_s`). Real runs with another pause or start temperature are refused.
- **Default:** `server-default` and `bench-default` use no tuning flags. **This Vulkan build then uses the integrated GPU, not the CPU.** Every server run also gets a context of 4,096 tokens, one chat, a fixed seed, temperature 0, thinking off, no prompt cache and more detailed logging. Say so when publishing.
- **Older results:** `"schema": 1` (listed in `results/summary.csv`) and `"schema": 2` used other prompts, another order or fixed cooldowns. Do not compare them with new ones.

## When a run starts

- **Refused:** on battery, with a closed lid, while another `llama-*.exe` or `ovms.exe` runs, or while somebody else's `engines/IN-USE.txt` exists.
- **Then it waits** until thermal zone TZS0 is at most 52 °C, TZS1 at most 45 °C and the processor under 5% busy, all for 10 seconds. After 25 minutes it starts anyway, with a warning and `started_warm` in the results. `watched_run.py` uses the same rule but starts nothing after 20 minutes.

**The lid:** while it is closed, this laptop holds the whole chip at about 8 W instead of 28 W. On 24 December that ended within two seconds after the lid was opened. So real runs also stop if it closes. Smoke tests only warn.

**The lock file:** two engines at once slow each other down. Whoever starts one on this laptop first creates `engines/IN-USE.txt` with one line, who and since when, and deletes it afterwards. The harness does this for a whole session, breaks included. A file counts as left over if the process it names (`pid 1234`) has ended. If it names none, it does so once it is over 40 minutes old and no engine runs.

## Clock, GPU and power

Once a second, each run records the clock per core type, thermal zones, battery, free RAM, processor load, the GPU's clock and what limits it, and the power of the chip. It also notes lid, user presence and power plan resets by other programs.

- **Fails** if working cores stay below 500 MHz for 10 seconds. Idle moments neither count nor reset this. On 24 December, with a closed lid, all cores were held at 0.4 GHz under load, and a ruined run was recorded as `ok`.
- **Warns** if the processor stays below its base clock under heavy load, if the chip gets under 10 W under load, if the GPU ran below 90% of its normal 1,950 MHz in over 10% of the time it was busy, or if speed falls steadily during the run. Intel's library names a "current limit" for the GPU even in healthy runs, so the name alone is no warning.
- **Cost:** about 0.5 to 1% of one core. Each record states its own (`sampler_cost`, `gpu_sensors`).

At rest the clocks look normal even then, and a cool start does not help. So run `clock_probe.py` before a long session: it measures under load.

## When else a run fails

- the charger is unplugged or the lid closed at any point
- the model hash, engine version or chat template is not the expected one
- a prompt token came from a cache, except in the caching test
- the engine's speed differs from the one it printed in its log by over 1%, or `llama-bench` samples do not match their average
- the port is taken, or answered by a process the harness did not start
- the engine stops, reports an error or loses the GPU
- **one answer takes longer than `request_limit_s`:** 1 hour, 10 minutes for n-gram drafting (row 7), or what the run sets in `config.toml`. The unfinished answer is kept with its text, token count and `stop_reason: timeout`. The engine is stopped, and the session goes on with the next run

Other warnings: free RAM below model size + 1 GiB, battery saver, short answers, client-side speed over 5% off, drafting requested but not used, and **a silence within a measured answer** of over 1 second and five times the usual one. Then something other than writing took place, such as compiling GPU code.

## Quality check

The 10 questions and rules are in `research/models.md`. A plain CPU run is asked twice; questions it fails, or answers differently, are dropped. A configuration passes only if every remaining question is right. Empty, looping, garbled or cut-off answers fail. With fewer than 5 usable questions there is no verdict. Different wording is reported, not failed.

Model-written code runs in a separate Python process with a 10-second limit, 512 MB, an empty folder and environment, no child processes, and file writing and network calls blocked. **This stops accidents; it is not a full sandbox.** Such code can still read files.

It catches broken output. It cannot detect a slight loss of quality.

## Verdicts of `compare`

By the rules in `experiments/RULES.md`:

- **Confirmed** needs three alternating rounds, ranges that do not overlap, and a gap larger than identical baseline runs were apart in the same session.
- **A round** is a finished run of the other setup with at least one finished baseline run since that setup's finished run before. So a failed run that is repeated later, or an extra baseline before a break, costs no other round. Every finished run counts for the speeds, the spread and the drift.
- **Skipped** are only runs that the harness itself marked as failed or invalid. The report names each with its reason, including runs that somebody stopped. If a run was taken out by hand, so that its record is gone or its status differs from the summary table, nothing in that comparison is confirmed.
- **From 1.5x on,** the other side is compared with the fastest baseline run instead of the usual one, so a baseline that moved can only make the gain look smaller. The report shows the speedup against both.
- **Drift:** beside every verdict stands how much the baseline changed from its first to its last run. Nothing is discarded for it.
- **"Unstable, repeat before relying on it":** the slowest and fastest baseline run were more than 20% apart. Then something has probably changed on the laptop.
- **No effect** comes with the smallest gain that this session could have confirmed.
- **One round** is "indicative only".
- **"Helped"** also needs a passed quality check for that configuration.

Chosen here, not in those rules: the overall verdict must hold for more than half of the prompts, and it warns when the two sides started over 3 °C apart, had pauses over 1 second apart, or differed by over 2 °C in TZS1 while writing. Reading and writing speed are judged separately.

### Why drift no longer discards a session

Until 24 December 2026, a session was discarded if the baseline moved more than 5% from its first to its last run, unless the gain was 1.5x or more. `simulate_rules.py` judges the same simulated sessions with and without that rule. The 9.5% noise comes from `research/method-review.md`. This harness should be steadier, so half and a quarter of it are shown, too.

| Noise between identical runs | Sessions discarded by the old rule | A real 1.3x gain is confirmed, old / now | False gains, old / now |
|---|---|---|---|
| 9.5% | 70% | 22% / 60% | 0.4% / 0.6% |
| 4.8% | 44% | 54% / 99% | 0.1% / 0.1% |
| 2.4% | 13% | 85% / 100% | 0% / 0% |

So the old rule mostly threw away good sessions. It prevented a few false gains, but only by discarding nearly everything. The real protection is that a gain has to exceed the spread of all baseline runs, and that every winner is measured again. Columns 2 and 4 are for a setting without any effect, 4,000 sessions each; column 3 has 400.

## Where results go

| Path | Content |
|---|---|
| `results/raw/<run id>.json` | Everything about one run: command, conditions, every repetition with its times and temperatures, samples, warnings |
| `results/raw/<run id>.running` | Only while that run is active. If it stays, the run was ended from outside, and `compare` names it as failed |
| `results/raw/<run id>.engine.log` | The engine's own log |
| `results/raw/<run id>.responses.jsonl` | `llama-server`'s final message for each request, without the prompt |
| `results/raw/<run id>.stdout.jsonl` | `llama-bench` output |
| `results/raw/plans/` | Every version of `LEDGER.md`, `PLAN.md` and `IDEAS.md` that a run has seen. Each record holds their SHA-256 (`plans_sha256`), so anybody can check that a prediction came before its run |
| `results/summary-<mode>.csv` | One row per prompt or test, then one per type and group. If the columns change, a new file with `-2` begins |
| `results/smoke/` | The same for smoke tests. **Never quote these.** |

Nothing is ever overwritten, and failed runs are kept as `failed`, without speeds. The project path, user profile, user and computer name and public keys are replaced by tags such as `<project>`.

**Before publishing,** look through the files anyway. The records contain every answer, also those to the held-out prompts (`"final": true`), and answers may repeat parts of the news articles in the summary prompts. Neither is ever shown on screen or written to the tables.

## What the figures mean

| Figure | Source |
|---|---|
| `prompt_tps`, `gen_tps` | The engine's own timings: reading and writing speed |
| `first_quarter_tps`, `last_quarter_tps` | Writing speed at the start and end of each answer, from token counts and arrival times. Empty for `llama-bench` and for answers under 32 tokens |
| `ttft_ms` | From sending the request to the first text. Includes loading the cache in the disk variant of row 16 |
| `available_ram_drop_mib` | Free RAM before the start minus the lowest value. Fairest between CPU and GPU, but other programs affect it |
| `peak_working_set_mib`, `peak_commit_mib` | Windows' peaks for the engine process, with and without files mapped from disk |
| `draft_acceptance` | Accepted / drafted tokens |
| `tzs0_c`, `tzs1_c` | Usual temperature of the two thermal zones while these answers were written. TZS1 is probably on the board. A hot laptop writes more slowly, but TZS1 is only a rough sign of it. Give it with every speed |
| `gpu_mhz`, `gpu_slow_pct` | Usual GPU clock, and how often it was below 90% of normal, both only while it was at least half busy. The JSON also names the limits |
| `chip_power_w` | Usual power of the whole chip, without RAM, while the GPU or at least 4 cores had work. The JSON also has the range |
| `model_buffers_mib` (JSON) | Where the weights are, a draft model included: `Vulkan0` is the GPU, `CPU_Mapped` and `CPU_REPACK` the CPU. Trust this over the engine's "offloaded N/N layers to GPU" line, which also appears in CPU-only runs |

**Start and end speed with drafting:** the accepted guesses of a round arrive together, so only whole rounds are counted. If a quarter of the answer has fewer than 4 rounds, both fields stay empty, and `quarter_note` in the JSON says why. A difference between start and end can come from heat, but also from more or fewer accepted guesses.

Statistics are median, min, max and sample standard deviation. Warm-up answers are saved but not counted.

## Adding things

- **A configuration:** one line in `config.toml` with a `base` and the flags to `add`. It inherits everything else, so its line is the whole difference. Do not sweep several values in one run.
- **A new flag:** put it in the `untried` list at the top. Remove it once the engine log proves that it works.
- **A draft model:** set `draft_model` and add the `--spec-*` flags. `llama-server` only.
- **A model or engine build:** its path or folder, hash or version, and source. A missing file stops a run with a clear message.
- **Prompts:** never change `standard` once a drafted run has used it, and never read `prompts/held-out/` while tuning.

## Limits

- `llama-bench` finishes one test before the next, so its tests do not take turns. Times and temperatures of its repetitions are estimates, correct to about a second.
- N-gram drafting (row 7) restarts the server before every measured answer, because it remembers earlier ones.
- **The OpenVINO build on the GPU** (row 27) runs without the engine's own warm-up, because that would leave a second copy of the model in RAM. The harness's warm-up compiles everything instead. Look for the silence warning in the first runs.
- Row 23 measures repeated starts: checking the hash has already put the file into memory. It is not the first start after a reboot.
- In row 16 the earlier answers of the chat are scripted, so all variants see the same text.
- Answers can differ between settings even at temperature 0, so `compare` counts identical ones.
- Which part of the laptop a thermal zone measures is unknown.
- **The runs `t2-*` pretend that guesses were right.** Their text is nonsense, and their speeds are never results. They only show how many usable tokens a drafting round needs.
- While a benchmark runs, Windows is asked not to sleep. This ends with the program and changes no setting.
