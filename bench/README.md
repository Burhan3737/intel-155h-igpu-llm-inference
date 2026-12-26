# Benchmark harness

Measures llama.cpp on this laptop through `llama-server` and `llama-bench`, and for row 15 OpenVINO's own server. Python 3.12 or newer, no packages to install. Run everything from the project root, on charger power and with the lid open.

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
python bench\engine_checks.py                                                  # checks it with the real engine and the tiny model, 18 minutes
```

`check` returns 1 as long as the optional file `main-q4-0` is missing, also if everything else is ready. So never chain another command to it with `&&`.

| Option | Effect |
|---|---|
| `--set NAME` | Another prompt set: `five` (our own prompts, twice each) to scan drafting settings, `short` for quick scans, `code-reasoning` (8 prompts) to count accepted guesses, `long` |
| `--rounds N` | Goes through the list N times. The first run opens every round, and in every second round the others come in reverse order, so that no setup always gets the warmer laptop: A B C, A C B. With `--rerun-first`, the first run also closes the session |
| `--final` | Uses the held-out prompts. Only to confirm a finished choice, never while tuning |
| `--smoke` | Uses the tiny model, to see whether the engine accepts the flags. Not a result |
| `--session ID` | Adds the runs to an earlier session, to repeat a failed run or to go on after a break. Refused if the harness or the settings have changed since |
| `--cooldown-limit S` | Longest wait for a cool and quiet laptop, in seconds |
| `--against RUN_ID` | Judges quality by a reference of another model file. `ovms-gpu` needs it |

Ctrl+C stops the engine and records the run as failed.

**Time (calculated from the runs of 24 December):** a run of `server-default` takes about 20 to 25 minutes, a headline run about 32, each plus 1 to 3 minutes of cooling, or up to 12 on a hot laptop.

### Only for a finished setup

```powershell
python bench\bench.py headline server-default WINNER                                     # writing without pauses, one round
python bench\bench.py headline server-default WINNER --rounds 3 --rerun-first --final    # the final confirmation, about 4 to 5 hours
python bench\bench.py compare server-default WINNER --headline

python bench\bench.py exam server-default server-cpu WINNER                              # 48 questions, 8 to 10 minutes per setup (estimate)
python bench\bench.py exam server-default server-cpu WINNER --second                     # only after a narrow fail: exactly 2 more wrong
python bench\bench.py ties server-gpu WINNER                                             # after both ran in one session
python bench\bench.py run server-default+long WINNER+long --rerun-first                  # one change: long answers, or random
python bench\bench.py headline server-default+thinking WINNER+thinking --rounds 1 --rerun-first   # thinking on, see below
```

- **`headline`** first writes for 5 minutes without counting. Then it goes through the 20 prompts for at least 25 minutes, or 160 with thinking on, until each was answered at least once. The laptop gets slower with time, so `compare` refuses headline runs with different times, and nobody can add such a run to a session. The speed of a prompt is its tokens divided by their writing time, over all its answers. The headline figure is the median of the 20 speedups. Drafting that remembers earlier answers cannot be measured this way, because it needs a new server for each answer.
- **The final confirmation can also run as a block of a list,** with `kind = "headline"`, `rounds = 3` and `final = true` (`results/phase-1/session.py`). That avoids the time from 03:30 to 04:20, when Windows may scan for viruses, and remembers what is done. If one of its runs is ended from outside, the whole block begins afresh.
- **`exam`** shows whether the setup still answers as well as `server-default`; see "The exam" below. The final confirmation needs it.
- **`ties`:** drafting shifts the last decimals of the engine's arithmetic. If two words are almost equally likely, that is enough to pick the other one, and the rest of the answer differs, too. This check asks the plain setup how close its two likeliest words were where the answers first differ. A small gap is harmless. After an exam, it runs by itself for every wrong answer.
- **The variations `random` and `long`** use our own five prompts, and one round counts as "indicative only". `random` uses the model card's settings, but without its presence penalty. `thinking` is a comparison of its own:

### Thinking on: a second comparison

With thinking on, the model first writes its thoughts and then the answer. In a count, drafting got clearly more usable tokens there (E044). So `server-default` and `server-igpu-dflash` get a second full comparison. DFlux is left out: there, it gave only 5% more usable tokens than DFlash (E045). **It always stands beside the main figure with thinking off, never instead of it.** If the main figure is missing, every report says so at its top and beside every verdict.

```powershell
python bench\bench.py run server-igpu-dflash+thinking --cooldown-limit 0      # first a count: how long are the answers, and do they finish?
python bench\bench.py headline server-default+thinking server-igpu-dflash+thinking --rounds 1 --rerun-first
python bench\bench.py compare server-default+thinking server-igpu-dflash+thinking --headline
```

- **Both sides think.** `compare` refuses a pair in which only one does, because the two did not do the same work. The 20 prompts are the usual ones. The context has 8,192 instead of 4,096 tokens, on both sides.
- **Also reported:** the time until an answer was finished (`answer_s`), and how many of its tokens were thinking and how many the answer. Once the texts of the two sides differ, one may think longer by chance. So only the median over many prompts says something about this time.
- **Limit:** 4,096 tokens, thoughts and answer together. This is an estimate: in E044, all 512 tokens of every answer were still thinking. The makers of DFlash used the same limit in their own test with thinking on.
- **An answer that reaches the limit does not count,** neither its speed nor its time. It is saved, marked NOT FINISHED and named by `compare`. A model that goes round in circles is easy to guess, and that would flatter drafting. A prompt without a finished answer in every run is left out on both sides. If fewer than three quarters of the prompts were finished on both sides, the report warns.
- **If more than 2 of the 20 answers of the count reach the limit,** raise it before the first timed comparison, for both sides: `max_tokens = 8192`, `context = 12288` and `request_limit_s = 7200` in the line `thinking` of `config.toml`.
- **Both sides are measured for the same time, at least 160 minutes** (`headline_minutes` in the same line). `server-default` needs about that long for the 20 prompts, our DFlash about an hour. If each side stopped once it had answered them all, the faster one would be measured only while the laptop is still cooler, and that alone would add 4-7% (simulated).
- **If the count shows longer answers, raise that number before the first timed run:** all tokens of its 20 answers divided by 4.6 tok/s, rounded up to the next ten minutes. 4.6 is the least that `server-default` is expected to write without pauses (E047). An answer that reached the limit counts with the limit of the headline. `compare` warns if one side was still measured over 10% longer.
- **It starts with one round,** and the baseline runs once more at the end: about 9 hours (calculated), so it needs a night of its own. Three rounds with a baseline rerun would take about 21 hours. A normal `run` is only good for counting.
- **The ten questions and the exam** are taken with thinking off, so they say nothing about these answers.

## What is measured

| Mode | Used for | Reports |
|---|---|---|
| `standard` | Most rows | Writing speed, reading speed and time to the first token: per prompt, per type, for our own and the public prompts, and for all |
| `headline` | Finished setups | Writing speed without pauses, and the same with the time for reading the prompt included (`answer_tps`) |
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
- **Every run whose speed counts also gets a check of the memory first.** On 25 December, some runs on the GPU turned out to be 5 to 15% slower from their first second on (`research/stops.md`). The likely reason is that the free memory was broken up into small pages. **Nobody has shown yet that filling the RAM repairs that:** in the only test (E099), the lasting slowdown was already gone, and filling only removed a short one in the first 4 to 5 seconds after loading. So the probe decides, not the filling. These steps are the same for every setup, `server-cpu` and OpenVINO included:
  1. `fill_ram.py` writes to a part of the free RAM once and gives it back: at most 14 GiB, and 10 GiB always stay free for other programs. On this laptop, that makes about 10 GiB.
  2. After the wait for a cool laptop, the official `llama-bench` times 40 passes of 4 tokens with the 9B on the GPU (the probe).
  3. What counts is the time that only one in eight of the last 20 passes stays below. A load that is slow only in its first 25 passes or so does no harm to a long run, and another program that is busy for a moment slows down only some passes. Slow memory makes every pass longer, by at least 4.4% in the official session. 172 to 175 ms are normal. If it is above 176 ms, all of this happens again. After three slow probes, the run has failed. Nothing of the setup has been started by then, so nobody can pick runs by their result.
  4. After the probe, it waits for the start temperature once more, at least 20 seconds.
- **No probe** for the ten questions, the exam, the near-tie check, runs with `--cooldown-limit 0` and smoke tests. If a run starts its engine several times, there is only one probe, because the state of the memory lasted from one load to the next.
- **After a run, its own log shows whether it had slow memory after all,** because the probe loaded the model itself. The server reads the last 4 tokens of every prompt in a pass of their own. The harness takes the time that only one in eight of these passes stays below, and compares it with the normal value of the same setup: 175.0 ms for `server-default`, 176.3 for `server-igpu-dflash`, 178.9 for `server-igpu-mtp45k-n3` and for every other setup. If the passes took over 2% longer, the run is repeated once, right away, whatever its speed was. Then the first record says `failed` and `"repeated": true`, and `compare` skips it. The second run counts in any case, with a warning if it was slow as well. With `--cooldown-limit 0`, there is only the warning. This check only exists for timed runs of `llama-server` with the 9B's usual file on the GPU, because no normal value is known for the others.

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
- the probe before the run is slow three times in a row, see "When a run starts"
- **the draft model makes no guesses.** In every mode, each answer of 8 or more tokens has to hold some. Otherwise the run would show the speed of the plain model under the name of the helper. N-gram drafting only guesses when text repeats itself, so there it is just a warning
- the engine stops, reports an error or loses the GPU. If somebody ended it, for example with `Stop-Process`, its exit code shows that: the record then says "ended from outside" and `"stopped": true`, and a crash does not
- **one answer takes longer than `request_limit_s`:** 1 hour, 10 minutes for n-gram drafting (row 7), or what the run sets in `config.toml`. The unfinished answer is kept with its text, token count and `stop_reason: timeout`. The engine is stopped, and the session goes on with the next run

Other warnings: free RAM below model size + 1 GiB, battery saver, short answers, client-side speed over 5% off, n-gram drafting that guessed nothing, and **a silence within a measured answer** of over 1 second and five times the usual one. Then something other than writing took place, such as compiling GPU code.

## Quality checks

### Ten questions, while tuning

The questions and rules are in `research/models.md`. A plain CPU run is asked twice; questions it fails, or answers differently, are dropped. A configuration passes only if every remaining question is right. Empty, looping, garbled or cut-off answers fail. With fewer than 5 usable questions there is no verdict. Different wording is reported, not failed.

Model-written code runs in a separate Python process with a 10-second limit, 512 MB, an empty folder and environment, no child processes, and file writing and network calls blocked. **This stops accidents; it is not a full sandbox.** Such code can still read files.

It catches broken output. It cannot detect a slight loss of quality: on 24 December only six questions counted, and six miss a setup that spoils one answer in ten in 53% of cases.

### The exam, for a finished setup

`exam.toml` holds 48 short questions with one right answer each: arithmetic, values from a text, small functions, JSON, dates, sorting and general knowledge. We wrote them ourselves instead of taking them from public collections. The rules were fixed before any drafting setup had answered one.

**Counted** are the questions that `server-default` gets right. The goal is at least 30. If fewer than 20 count, no other setup may take the exam, because a verdict would say too little. **The measure is `server-cpu`:** it shows how many of them go wrong just because another chip rounds differently.

| Wrong answers, compared with `server-cpu` | Verdict |
|---|---|
| At most 1 more | **Passed** |
| Exactly 2 more | **Not passed yet.** One second exam with new questions decides. There, the setup may get no more wrong than `server-cpu`, so at most 2 more over both exams together. Otherwise it has failed for good |
| At least 3 more | **Failed** for good, without a second exam |

- **Until a setup has passed, nothing may be published as checked for quality.**
- **Every wrong answer gets the near-tie check** (`ties`) by itself, right after the exam. `compare` shows its result beside the answer. It can explain a mistake, but it never turns a fail into a pass. If this check breaks off, repeat it with `ties server-default NAME --exam`.
- **The first finished exam counts,** for every setup and for the two references, and so does the first finished second exam. So nobody can repeat one until the result is welcome. With other flags, another model or draft file, or a new DLL of our own, a setup counts as a new one.
- **The questions and rules stay as they are** once any setup but the two references has answered them. The rules are in `exam.py`, `quality.py` and `sandbox.py`. After a later change to one of these files, the command refuses to run. Before that, a change only means that both references have to answer again.

Once both references have answered, `exam NAME` is enough for every later setup. The exam measures no speed, so it does not wait for a cool laptop. It is only for `llama-server` runs with mode `standard` and the model file of the references.

**How much a verdict is worth** stands beside it. This table shows how often a setup fails, depending on how many answers it spoils. The first figure is for one exam alone, the second for the whole rule with the second exam. All of them are calculated. The last column shows false alarms: a practically harmless setup can fail by chance. The second exam prevents most of these and lets hardly any bad setup through.

| Counted questions per exam | Wrong with `server-cpu`, per exam | Spoils 1 answer in 10 | 1 in 5 | Only 1 in 100 |
|---|---|---|---|---|
| 30 | none | 81.6% → 80.7% | 98.9% → 98.9% | 3.6% → 1.2% |
| 40 | none | 92.0% → 91.7% | 99.9% → 99.9% | 6.1% → 2.5% |
| 40 | 1 | 77.7% → 76.1% | 99.2% → 99.2% | 0.7% → 0.1% |

**This rule was changed on 24 December 2026. At that point, no drafting setup had taken the exam, and neither had the two references.** Before, 3 more wrong answers also led to a second exam, with the same limit of 2 more over both exams together. Such a setup would have had to get fewer of the new questions wrong than `server-cpu`. If `server-cpu` gets all of them right, that is impossible. So now only exactly 2 more lead to a second exam, and 3 more are a fail. The limit over both exams is still the same. The change made the rule slightly stricter: no setup can pass now that would have failed before.

#### The second exam

`exam-2.toml` does not exist yet. It is written when a setup needs it for the first time:

1. **Write about 48 new questions.** Whoever writes them must not have seen any answers and opens nothing in `results\` and no report about the exam. The file has the form, the mix of topics and the difficulty of `exam.toml`, but new IDs, and every right answer has to fit into 200 tokens. `exam.toml`, `exam.py`, `quality.py` and `sandbox.py` stay unchanged.
2. **Then check them in `test_bench.py`:** a solution in `SOLUTIONS` for every new function, and every expected answer worked out a second time, as in `test_the_expected_answers`. All tests have to pass.
3. **The two references answer first:** `exam server-default server-cpu --second`. Here, too, at least 20 questions have to count. If fewer do, they may still be changed now.
4. **Then the setup:** `exam NAME --second`. The command refuses a setup whose first exam did not end with "not passed yet", or whose flags or files have changed since.

All setups with a narrow fail get the same second questions.

## Verdicts of `compare`

By the rules in `experiments/RULES.md`:

- **Confirmed** needs three alternating rounds, ranges that do not overlap, and a gap larger than identical baseline runs were apart in the same session. The gap also has to be at least 3%, because less always counts as noise.
- **A round** is a finished run of the other setup and a finished baseline run right before or after it. Further setups may lie in between, and every run belongs to one round only. So A B C B A holds two rounds for B and one for C, and a failed run that is repeated later, or an extra baseline before a break, costs no other round. Every finished run counts for the speeds, the spread and the drift.
- **Warnings:** the report lists every warning of the compared runs, with the name of the run. They do not change the verdict, so read them.
- **The probe:** the report shows for every run how long a pass of the probe took right before it. It warns if there was none, as in all runs before 25 December 2026, or if it was too slow. This does not change the verdict either.
- **Skipped** are only runs that the harness itself marked as failed or invalid. The report names each with its reason, including runs that somebody stopped. On the held-out prompts, a stopped run blocks the comparison: the final figure must not rest on an interrupted session. If a run was taken out by hand, so that its record is gone or its status differs from the summary table, nothing in that comparison is confirmed.
- **From 1.5x on,** the other side is compared with the fastest baseline run instead of the usual one, so a baseline that moved can only make the gain look smaller. The report shows the speedup against both.
- **Drift:** beside every verdict stands how much the baseline changed from its first to its last run. Nothing is discarded for it.
- **"Unstable, repeat before relying on it":** the slowest and fastest baseline run were more than 20% apart. Then something has probably changed on the laptop.
- **No effect** comes with the smallest gain that this session could have confirmed.
- **One round** is "indicative only". If the baseline ran only once, nobody knows the noise, and the report shows `?` for it.
- **"Helped"** also needs a passed check with the ten questions for that configuration, or on the held-out prompts a passed exam. A setup that fails either of them is "Worse". After a narrow fail in the exam, only a passed second exam will do, also while tuning. All of this counts only for the same flags, the same model and draft files and, with our own build, the same DLL.

Chosen here, not in those rules: the overall verdict must hold for more than half of the prompts, and it warns when the two sides started over 3 °C apart, had pauses over 1 second apart, or differed by over 2 °C in TZS1 while writing. Reading and writing speed are judged separately.

### Why drift no longer discards a session

Until 24 December 2026, a session was discarded if the baseline moved more than 5% from its first to its last run, unless the gain was 1.5x or more. `simulate_rules.py` judges the same simulated sessions with and without that rule. The 9.5% noise comes from `research/method-review.md`. This harness should be steadier, so half and a quarter of it are shown, too.

| Noise between identical runs | Sessions discarded by the old rule | A real 1.3x gain is confirmed, old / now | False gains, old / now |
|---|---|---|---|
| 9.5% | 70% | 22% / 60% | 0.4% / 0.6% |
| 4.8% | 44% | 54% / 99% | 0.1% / 0.1% |
| 2.4% | 13% | 85% / 100% | 0% / 0% |

So the old rule mostly threw away good sessions. It prevented a few false gains, but only by discarding nearly everything. The real protection is that a gain has to exceed the spread of all baseline runs, and that every winner is measured again. Columns 2 and 4 are for a setting without any effect, 4,000 sessions each; column 3 has 400. Since 25 December 2026, less than 3% always counts as noise. Simulated again with that rule, all figures in this table stay the same.

### Tokens per drafting round

If a side drafts, the report also shows how many usable tokens a round gave: the accepted guesses plus the one token that the main model adds itself. This is a count. Heat, pauses and other programs do not change it, so it needs neither rounds nor a verdict. For example, are 11 guesses worth more than 7?

```powershell
python bench\bench.py run server-igpu-dflash server-igpu-dflash-n11 --set code-reasoning --cooldown-limit 0
python bench\bench.py compare server-igpu-dflash server-igpu-dflash-n11
```

## Our own engine builds (row 11)

The build `own` is a copy of the official folder in which one file, `ggml-vulkan.dll`, is ours. In `config.toml`, `own_dll` names that file, and `switches` lists every change in it with the value that switches it off. A build without `switches` counts as unchanged code.

Every record holds the hash of the file and the value of every switch (`own_build`), also while all of them are off. **An engine ignores a variable it does not know without a word.** So a run fails if the file is still the official one, or if the engine's log does not name every active switch with its value. And a run with another build may not set them.

| `compare` with | What the report says |
|---|---|
| **the setup to beat:** the best one without the change, `to_beat` in `config.toml` | **The main comparison. Only this says whether the change is a gain.** It stands at the top of every report about that run and beside every verdict, whatever the baseline. If the setup to beat is missing in the session, the report warns |
| `server-default` or any other run | The total speedup, which is allowed. Beside every verdict stands "own build, changed code", the hash, the active switches, and that the difference cannot be credited to the patch |
| **the control:** the same file with that switch off, and nothing else different | What the change does. No other comparison shows that, but it never counts as "Helped" |
| the official build, against the control | What our compiler alone has changed. Every report about our build shows this for its session, or warns that a run for it is missing |

**Why the control is not enough:** without the change, checking more than 8 tokens at once is slow, and nobody would use 11 guesses then. So a comparison with the control at 11 guesses makes the patch look better than it is. The setup to beat is `server-igpu-dflash` with its 7 guesses. A server run with an active switch is refused if it names no setup to beat.

One session therefore needs, with the same prompts: `server-default`, `server-igpu-dflash`, `server-own-dflash` (against the official build), `server-own-dflash-n11` (the control) and `server-own-dflash-n11-16`. For single passes, `passes-official`, `passes-own` and `passes-own-16` are enough.

**The second change,** `GGML_VK_GDN_DIRECT_STATE`, keeps the 7 guesses. So its control is `server-own-dflash`, and the run with the change is `server-own-dflash-state`. All answers must be identical to those of the control. `compare` counts them.

**Several changed files in one folder:** then `own_files` takes the place of `own_dll`. It lists every one of them with the hash of the file that was tested, also a file beside the model that a switch names, such as the small word table of `LLAMA_WORD_TABLE`. Every run checks these hashes first and refuses any other file. All comparisons stay the same, and "the same DLL" then means that all of these files are the same.

**A change that the device can refuse:** its switch stands in the log even then, and the usual GPU program runs. For such a switch, `proof` lists what else the log has to say, and a run without that fails. `more_patches` is only for the tests. It names patches in other folders below `engines/patches/`, so that a switch in them cannot be forgotten either.

## OpenVINO's own server (row 15)

`ovms-gpu` and its variants run Qwen3.5-9B in OpenVINO Model Server instead of llama.cpp. **This compares two engines and never counts toward the speedup,** because that server needs a converted model file of its own.

- **Chat memory (KV cache):** this server keeps it in 4 bits, llama.cpp in 16. That is a difference in precision, not only in speed. Every record says what was used (`chat_memory`), and `compare` names the difference. `ovms-gpu-kv8` uses 8 bits, the only other value in the server's guide.
- **Speeds:** it reports no times. So `compare` uses the harness's clock for both sides, and the wait for the first text instead of the reading speed. For llama.cpp, that clock and the engine's own agreed within 0.01%. The server sends its first text two tokens late, which makes this wait a little longer. The writing speed takes it into account.
- **Prompts:** it gets the bare question and adds the chat format by itself. `compare` warns if the two engines counted different numbers of tokens for the same prompt.
- **Accepted guesses** come from its log.
- **Quality:** use the reference of llama.cpp's model file: `quality ovms-gpu --against RUN_ID`.
- **The same in every run:** no prompt cache, no telemetry, and the log levels. Its log stays at `INFO`, because `DEBUG` would write the prompts into it.
- **Not possible:** `--smoke` (there is no tiny model), `headline`, `--final` and the long chats.

## Where results go

| Path | Content |
|---|---|
| `results/raw/<run id>.json` | Everything about one run: command, conditions, every repetition with its times and temperatures, samples, warnings |
| `results/raw/<run id>.running` | Only while that run is active. If it stays, the run was ended from outside, and `compare` names it as failed |
| `results/raw/<run id>.engine.log` | The engine's own log |
| `results/raw/<run id>.responses.jsonl` | The server's final message for each request, without the prompt |
| `results/raw/<run id>.stdout.jsonl` | `llama-bench` output |
| `results/raw/plans/` | Every version of `LEDGER.md`, `PLAN.md` and `IDEAS.md` that a run has seen. Each record holds their SHA-256 (`plans_sha256`), so anybody can check that a prediction came before its run |
| `results/summary-<mode>.csv` | One row per prompt or test, then one per type and group. If the columns change, a new file with `-2` begins |
| `results/smoke/` | The same for smoke tests. **Never quote these.** |

Nothing is ever overwritten, and failed runs are kept as `failed`, without speeds. The project path, user profile, user and computer name and public keys are replaced by tags such as `<project>`.

**Before publishing,** look through the files anyway. The records contain every answer, also those to the held-out prompts (`"final": true`), and answers may repeat parts of the news articles in the summary prompts. Neither is ever shown on screen or written to the tables.

## What the figures mean

| Figure | Source |
|---|---|
| `prompt_tps`, `gen_tps` | The engine's own timings: reading and writing speed. For OpenVINO's own server, `gen_tps` comes from the harness's clock and `prompt_tps` is empty |
| `first_quarter_tps`, `last_quarter_tps` | Writing speed at the start and end of each answer, from token counts and arrival times. Empty for `llama-bench` and for answers under 32 tokens |
| `ttft_ms` | From sending the request to the first text. Includes loading the cache in the disk variant of row 16 |
| `available_ram_drop_mib` | Free RAM before the start minus the lowest value. Fairest between CPU and GPU, but other programs affect it |
| `peak_working_set_mib`, `peak_commit_mib` | Windows' peaks for the engine process, with and without files mapped from disk |
| `draft_acceptance` | Accepted / drafted tokens |
| `tokens_per_round` (JSON) | Usable tokens per drafting round: accepted guesses plus one. The first token of an answer is left out, because it comes from reading the prompt |
| `answer_s` | Seconds from sending the request to the last word of a finished answer. Only with thinking on and in row 29 |
| `thinking_tokens`, `answer_tokens` | With thinking on: the tokens up to the mark `</think>`, and those after it. The mark counts as thinking |
| `unfinished` | With thinking on: how many answers reached the token limit. None of their figures counts |
| `helper` (JSON, in `draft_model`) | Who made the draft model, and its licence. Every report about a drafted run names both |
| `chat_memory` (JSON) | In what form the engine keeps the chat, by its own log: `f16` are 16-bit numbers, `u4` 4-bit ones |
| `own_build` (JSON) | For our own engine build: its file, the hash, and the value of every switch. With several files, `files` has the hash of each, and `sha256` stands for all of them together. Empty for official builds |
| `tzs0_c`, `tzs1_c` | Usual temperature of the two thermal zones while these answers were written. TZS1 is probably on the board. A hot laptop writes more slowly, but TZS1 is only a rough sign of it. Give it with every speed |
| `gpu_mhz`, `gpu_slow_pct` | Usual GPU clock, and how often it was below 90% of normal, both only while it was at least half busy. The JSON also names the limits |
| `chip_power_w` | Usual power of the whole chip, without RAM, while the GPU or at least 4 cores had work. The JSON also has the range |
| `model_buffers_mib` (JSON) | Where the weights are, a draft model included: `Vulkan0` is the GPU, `CPU_Mapped` and `CPU_REPACK` the CPU. Trust this over the engine's "offloaded N/N layers to GPU" line, which also appears in CPU-only runs. In llama.cpp's OpenVINO build (row 27), the GPU is called `OPENVINO1`. There, the weights take more room than in the files, because that build turns the 5- and 6-bit weights into 8-bit ones and, judging by the sizes, the draft's 4-bit word table as well |
| `probes` (JSON) | The probes of the memory before this run, the last one right before it: how much RAM was filled (`filled_mib`), the wait for a cool laptop (`start`), the free RAM (`free_ram_mib`), the time that only one in eight of the last 20 passes stays below (`pass_ms`), its limit (`limit_ms`), their median (`median_ms`, only for information) and all 40 times (`samples_ms`) |
| `memory_handed_out_s` (JSON) | How long Windows took to hand out the memory for the main model, by the engine's log. Only for information: right after the RAM was filled, it says nothing about the speed. Empty for `llama-bench` and OpenVINO's own server |
| `passes_of_4` (JSON) | How long a pass of 4 tokens took in the run itself (`ms`), the normal value for this setup (`normal_ms`), and the difference in percent (`slower_pct`). `repeated` is true if the run does not count because of that |

**Start and end speed with drafting:** the accepted guesses of a round arrive together, so only whole rounds are counted. If a quarter of the answer has fewer than 4 rounds, both fields stay empty, and `quarter_note` in the JSON says why. A difference between start and end can come from heat, but also from more or fewer accepted guesses.

Statistics are median, min, max and sample standard deviation. Warm-up answers are saved but not counted.

## Adding things

- **A configuration:** one line in `config.toml` with a `base` and the flags to `add`. It inherits everything else, so its line is the whole difference. Do not sweep several values in one run.
- **A new flag:** put it in the `untried` list at the top. Remove it once the engine log proves that it works.
- **A draft model:** set `draft_model` and add the `--spec-*` flags. `llama-server` only. Its entry under `[models]` needs `helper`: who made it, and its licence. **DFlux states no licence for its weights.** So it is only for our own measurements, and nobody may pass on the file or a converted copy.
- **A model or engine build:** its path or folder, hash or version, and source. A missing file stops a run with a clear message. If a model is a folder, its hash covers all files in it. With an empty `sha256`, `check` tells you the hash.
- **Our own engine build:** a copy of the official folder with our file in it, plus `own_dll`, or `own_files` for several, and `switches`, see above. A server run with an active switch also needs `to_beat`.
- **Prompts:** never change `standard` once a drafted run has used it, and never read `prompts/held-out/` while tuning. The questions of the exam must not change either, see "The exam".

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
