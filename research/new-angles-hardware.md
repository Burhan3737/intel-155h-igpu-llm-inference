# New angles: hardware and system side

**Final version, 24 December 2026.** Research only: no engine was run, nothing was installed and no setting was changed. My own list was saved before I read `experiments\IDEAS.md`, `experiments\RULES.md` and `research\engine-level-tweaks.md`. Figures "from the logs" are my evaluation of the four runs in `results\raw\`. All predictions and chances are estimates.

## Answer first

- **The slowdown on the hot laptop seems to come from the RAM, not from the GPU or the CPU.** On the GPU, only work that reads a lot of RAM gets clearly slower. Heavy computing stays fast, and while it runs, the writing speed recovers. Most likely the single RAM module gets too hot and is slowed down to protect it. I am about 70% sure. Nobody has read its temperature yet.
- **This matters for the headline test,** because continuous writing happens in exactly this state. What counts there is how much RAM is read per token, and computing is almost free. So I expect DFlash to gain **more** on the hot laptop than on the cool one: 2.1-2.4x at the median instead of about 1.9x (both calculated; `CONTEXT.md` estimates 1.3-1.9x). 3x would then need about 3.6 usable tokens per round instead of 4.4-6.6. DFlash has 2.85 at the median so far.
- **Software has little left to give for plain writing:** about 9% for short answers (CPU instead of GPU) and perhaps 10-20% for continuous writing.
- **The bigger gains need work on the laptop itself:** cooling the RAM, or a second module.
- **Test first: idea 1,** a loop of 20-25 minutes that needs no new code.

**Words:** a *pass* is one run through the 9B. In a drafting *round*, a helper guesses some tokens and the 9B checks them all in one pass. *Usable tokens* are the correct guesses plus one. *Reading* is processing the prompt, *writing* is generating the answer. TZS0 is the sensor near the chip, TZS1 a second one, probably on the board. *Hot* means TZS1 at 58 °C or more.

## Why I suspect the RAM

**1. Heavy computing lets the writing speed recover.** Reading a long prompt is almost pure computing, with about a tenth of the RAM traffic of writing. These four answers began without a pause (from the logs):

| Run, answer | Writing before | Then | Writing after, first 100 tokens |
|---|---|---|---|
| GPU, second run, no. 12 | 221 ms per token | 7 s of reading, as fast as after a pause | 183 ms |
| GPU, first run, no. 12 | 240 ms | 8 s of reading, 12% slower than after a pause | 206 ms |
| CPU, first run, no. 12 | 358 ms | 27 s of reading, chip at 97 °C | 237 ms |
| CPU, second run, no. 12 | 320 ms | 23 s of reading, chip at 97 °C | 223 ms |

On the cool laptop, a token takes 177 ms on the GPU and 160-170 ms on the CPU. A limit on power or chip temperature would not relax during heavy computing.

**2. On the GPU, checking four tokens took the same time hot and cool.** Again without a pause before the answer:

| GPU answer | One token, before | Four tokens in one pass | One token, next 100 | One token, at the end |
|---|---|---|---|---|
| Cool: second run, no. 6 | 177 ms | 194 ms | 177 ms | 177 ms |
| Hot: first run, no. 18 | 224 ms | 188 ms | 217 ms | 225 ms |
| Hot: second run, no. 18 | 249 ms | 194 ms | 240 ms | 250 ms |
| Hot: second run, no. 24 | 252 ms | 196 ms | 249 ms | 262 ms |

All six hot cases took 188-200 ms. Caveat: each is a single pass, right after 1-8 seconds of reading, so it may have profited from that rest.

**3. The speed follows the board sensor, in both GPU runs.** Median writing speed in tok/s, at least 30 seconds into an answer:

| TZS1 | First run | Second run |
|---|---|---|
| Up to 57 °C | 5.4-5.7 | 5.6-5.7 |
| 58 °C | 5.0 | 5.7 |
| 59 °C | 4.6 | 5.0 |
| 60 °C | 4.5 | 4.6 |
| 61 °C | 4.3 | 4.3 |
| 62 °C | 4.4 | 3.9 |

The chip sensor read only 70-85 °C. When the board cooled from 62 to 58 °C in the middle of the first run, the speed came back from 4.2 to 4.9. So heat fits better than time.

**4. The mechanism exists on this chip.** Intel's datasheet says the memory controller reads the RAM's own temperature, adjusts the refresh rate "as needed", and can "throttle read and write commands" to a set percentage: [Intel Memory Thermal Management](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/intel-memory-thermal-management/). Whether Lenovo uses this limit is unknown.

**5. Owners of other laptops report the same.** Here, writing falls from about 29 to 20 GB/s.

- Framework 13 (AMD): RAM speed fell [from 32 to 20 GB/s at 79-80 °C](https://community.frame.work/t/fw13-hx-370-2x48gb-ram-thermal-throttled-by-ram/72299/30), noticed through uneven LLM speed. Soft pads [kept it at 75 °C and ended the slowdown](https://community.frame.work/t/fw13-hx-370-2x48gb-ram-thermal-throttled-by-ram/72299/31). Touching the RAM chips [ended it at once](https://community.frame.work/t/fw13-hx-370-2x48gb-ram-thermal-throttled-by-ram/72299/39), which would fit our fast start after a short pause. [One owner](https://community.frame.work/t/fw13-hx-370-2x48gb-ram-thermal-throttled-by-ram/72299/36) saw equally hot modules without a slowdown.
- Framework 12 (one module): the RAM reached [96 °C with llama.cpp on the integrated GPU](https://community.frame.work/t/terribly-hot-ram-temps/81448), while the chip stayed below 85 °C. Later, under Linux and with another build, it stayed below 70 °C.

**Against it:** I found no way to read our module's temperature without administrator rights. The main alternative is a GPU that is short of power. Idea 1 separates the two.

## The ideas, ranked

| # | Idea | Prediction | Chance | Already in the plan? |
|---|---|---|---|---|
| 1 | Measure small passes on the hot laptop | DFlash 2.1-2.4x at the median in continuous writing, cool 1.9x | 60% | Partly: T1 (cool laptop) and T3, which suspects power or the GPU clock and expects an unchanged gain |
| 2 | Rank helpers and patches by RAM read per usable token | Limits when hot: DFlash 2.4x, with the two-step word table 2.6x | 60% | Partly: the memory limits in `CONTEXT.md`, not for the hot laptop |
| 3 | Make less heat while the GPU writes | 0-15% in continuous writing | 30% | Partly: rows 4 and 26 |
| 4 | Cap the CPU clock for CPU-only writing | Continuous: 4.2-5.2 tok/s instead of 3.0-4.4. Short answers unchanged | 45% to beat the hot GPU by 10% | Partly: row 2 |
| 5 | Both chips on the same matrix | At most 5-15%, short answers only | 20% | No, `phase-1-checklist.md` calls it "not applicable" |
| 6 | Vulkan SDK as a plain folder | None by itself; unblocks patches P2 and P7 | 80% that it works | No |

None of them changes the model, its file format or the hardware. Ideas 1, 3, 4 and 6 change no answer by themselves. Drafting (idea 2), the two-step word table, K3 and idea 5 can change the wording slightly, because they calculate in another way. They need the quality check.

### 1. Measure small passes on the hot laptop

**How it works:** plain writing reads all 5.2 GB of weights for every token. A DFlash round reads them once, plus 0.95 GB for the draft, and yields several tokens. If RAM is the brake, a round costs about 1.2 written tokens when hot, against about 1.5 when cool. At the median that would be at most about 9.5 tok/s, against 3.9-4.0 without drafting.

**Test, 20-25 minutes, from a cool start, in Git Bash.** The loop itself heats the laptop up:

```bash
for i in 1 2 3 4 5 6; do
  ./engines/llama.cpp-b13683-vulkan/llama-bench.exe -m models/gguf/Qwen3.5-9B-Q4_K_M.gguf -dev Vulkan0 -ngl 99 \
    -p 1,4,8 -n 0 -r 300 --delay 0 -o jsonl >> results/raw/hot-passes.jsonl
done
```

- Each size runs for about a minute per turn. `test_time` is the start and `samples_ns` holds every single pass. Leave out the first 30 seconds of each size, because loading the model is a rest.
- GPU writing needs 4-5 minutes to bring TZS1 to 58 °C and 11-13 minutes to reach 62 °C (from the logs). So the first turn shows the cool laptop and the last three the hot one.
- Log beside it: GPU clock and watts with the new `gpu_sensors.py 1600`, temperatures (in kelvin) with `typeperf "\Thermal Zone Information(*)\Temperature" -si 1 -f CSV -o results\raw\hot-passes-temp.csv`, which is part of Windows.
- **Control:** one last turn with `GGML_VK_FORCE_MMVQ=1` and `-p 1` (K3 in the idea list). One-token passes use another GPU program here than passes of 2-8 tokens ([source, lines 8809-8855](https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L8809-L8855)). I expect less than 5% difference (80%).

| Result when hot | Meaning | Next step |
|---|---|---|
| All three sizes take 240-290 ms, and the GPU clock stays high | RAM (my prediction) | Idea 2, and expect more from DFlash |
| One token takes about 250 ms, 4 and 8 tokens stay as fast as when cool, and K3 cures it | The one-token GPU program | Keep the K3 setting |
| 8-token passes slow down most, and the GPU clock falls below about 500 MHz | Power or clock limit | Fewer guesses when hot |

**Difference to T3:** T3 expects DFlash to keep its gain to within 10%. I expect it to grow by 10-25%.

**Optional proof without the engine, 10 minutes:** a small script in which four threads keep reading a large array. If its GB/s fall while the chip stays cool, RAM heat is nearly certain.

**If I am wrong about the RAM:** drafting could suffer more than plain writing. During the clock fault, with about 8 W for the whole chip, a DFlash round cost at least 2.3-2.6 written tokens, which leaves about 1.1x at the median. An MTP round with one guess cost about 1.2. This is fault data and shows only the direction.

**What could go wrong:** the clock fault must be gone, and room temperature shifts the result. **Honesty:** cooler RAM would also speed up the baseline and shrink the ratio, so publish tok/s for both the cool and the hot laptop.

### 2. Rank helpers and patches by RAM read per usable token

**How it works:** if idea 1 holds, the limit in continuous writing is usable tokens x 5.2 GB ÷ GB read per round. Real gains will be lower where computing takes longer than reading.

| Setup | GB per round | Usable tokens, median | Limit when hot |
|---|---|---|---|
| Plain writing | 5.2 | 1 | 1.0x |
| Plain writing + two-step word table | 4.7 | 1 | 1.1x |
| Qwen3.5-0.8B, 8 guesses | about 14 | 3.21 | 1.2x |
| EAGLE-3, 5 guesses | about 6.6 | 1.93 | 1.5x |
| MTP, 3 guesses, full table | 8.2 | 2.63 | 1.7x |
| MTP, 3 guesses, 98,304 or 45,301 rows (E008, E009) | 6.7 or 6.1 | 2.6 (assumed) | 2.0x or 2.2x |
| **DFlash, 7 guesses** | 6.15 | 2.85 | **2.4x** |
| **DFlash + two-step word table** | 5.65 | 2.85 | **2.6x** |

- **Evidence:** usable tokens from `results\feasibility.md`, sizes from the model files and `new-angles-decoding.md`. The two-step word table is idea 1 in that file; I had the same thought, so use that version.
- **What it means for 3x:** about 3.6 usable tokens per round with DFlash, about 3.3 with the two-step table.
- **Test, about 20 minutes, right after idea 1 while the laptop is still hot:** `python bench\bench.py sustain server-gpu server-igpu-dflash --rerun-first --minutes 6 --cooldown-limit 1`. It repeats the factual prompt, the median one for DFlash. Later the same with the best MTP file. The next harness version replaces `sustain` with `headline`, which takes over 30 minutes per setup.
- **What could go wrong:** it all depends on idea 1.

### 3. Make less heat while the GPU writes

**How it works:** between 58 and 62 °C on the board, each degree went with about 0.2-0.4 tok/s less. While the GPU writes, a CPU thread prepares the work and waits, perhaps at a needlessly high clock.

- **Try, one at a time:** `--prio -1` (energy-saving mode for the engine's threads, [Microsoft on EcoQoS](https://devblogs.microsoft.com/performance-diagnostics/introducing-ecoqos/)); the server on the two low-power cores (affinity `0x300000`); Windows "Best power efficiency", because row 4 lists only "Best performance".
- **Prediction:** 1-2 °C less and 0-15% faster continuous writing.
- **Test, about 25 minutes:** heat the laptop up, then 4 minutes per variant, the default first and last. **Stop early** if `gpu_sensors.py` shows less than 1 W for the CPU cores while the GPU writes.
- **What could go wrong:** slower hand-over between CPU and GPU, costing a few percent.
- **Not possible:** a cap on the GPU clock. Intel's driver reports that software cannot control it on this laptop.

### 4. Cap the CPU clock for CPU-only writing

**How it works:** the CPU waits for RAM anyway, so extra clock only makes heat. That heat takes the chip to 97 °C and the board to 78 °C, against 62 °C in GPU runs.

- **Evidence from the logs:** in both CPU runs, writing stayed at 5.9-6.3 tok/s as long as the chip was at 96 °C or less, although the average clock varied from 194 to 292% of its base value. At 97-98 °C it fell to 3.0-4.4. On an NVIDIA RTX PRO 6000, [writing speed stayed the same from 2842 down to 180 MHz](https://arxiv.org/html/2501.08219v4), with 42% less energy.
- **Why not just fewer threads (row 2)?** The remaining cores may clock higher and stay as hot. Test both.
- **Prediction:** the best cap lies between 1600 and 2100 MHz. Short answers stay at 6.0-6.2 tok/s.
- **Test, about 25 minutes:** `llama-bench` with `-dev none -p 0 -n 128` at 1500, 1800, 2100 and 2400 MHz, in this order, then 10 minutes of `sustain server-cpu` at the lowest cap that costs less than 3%.

```powershell
powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCFREQMAX 1800    # efficient cores
powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCFREQMAX1 1800   # fast cores
powercfg /setactive SCHEME_CURRENT
# Restore: the same three lines with 0, which means "no cap" and is today's value
```

- **Needs its own decision:** the project rules name only the power mode for row 4, and this changes another [Windows power setting](https://learn.microsoft.com/en-us/windows-hardware/customize/power-settings/options-for-perf-state-engine-maxfrequency). `--prio -1` is a variant without that change.
- **What could go wrong:** the firmware may ignore the cap, so check `cpu_performance_pct`. If RAM heat is the brake, CPU-only writing still slows down, only less. Drafting needs more computing, so its best cap will be higher.
- **Warning:** both times, the clock fault began during CPU-only writing at 93-98 °C, never during a GPU run. After the repair, test the capped version first and plain `server-cpu` last.

### 5. Both chips on the same matrix

- **How it works:** each chip computes a part of every matrix at the same time, to use the RAM connection better. On a phone chip this raised RAM use [from 43 to 60 of 68 GB/s](https://arxiv.org/html/2501.14794v2).
- **Prediction:** 0.85-1.05x with the official files, 1.05-1.15x with own code. **Nothing in continuous writing,** because the hot RAM is the limit there.
- **Test, 10 minutes:** a GPU server and a CPU server side by side on a cool laptop (about 14 GB of RAM). If both speeds add up to about 7 tok/s, go on; at about 6, drop it. Next step: `ggml-rpc-server.exe -d CPU` on 127.0.0.1, then `llama-bench -rpc ... -sm tensor`.
- **What could go wrong:** about 64 hand-overs per token, each with a wait.

### 6. Vulkan SDK as a plain folder

- **How it works:** P2 and P7 are blocked because the SDK is a system install. Its installer has an option, `copy_only=1`, that "copies SDK files, but makes no registry changes and does not require administrative permissions" ([release notes](https://vulkan.lunarg.com/doc/view/1.3.296.0/windows/release_notes.html)).
- **Prediction:** no gain by itself. The estimates in the idea list are 20-30% faster reading in long chats (P2) and 0-8% faster writing (P7).
- **Test, about 15 minutes:** unpack into `engines\` and compile one shader.
- **What could go wrong:** the installer has changed since 2025, so check the option for the chosen version. **Needs its own decision:** the project rules name the SDK itself as off limits, and a plain folder does not change that.

## Only possible by hand

| What | Expected effect | Notes |
|---|---|---|
| **Cool the RAM:** raise the laptop and point a small fan at the underside | Continuous plain writing 5.0-5.6 instead of 3.9-4.3 tok/s (60%) | 12 minutes with and 12 without. The baseline gets faster too. HWiNFO may show the RAM temperature, but it needs administrator rights and loads a driver |
| Thermal pads on the RAM module | As above | **Hardware change,** opens the laptop |
| Second matching RAM module | Plain writing 1.8-2x, cool and hot | **Hardware change,** needs a new baseline |
| Lenovo mode "Extreme Performance" (Fn+Q) | 0-30% in continuous writing (35%) | Now on automatic, see below. Same mode for before and after |
| Ask Lenovo why the RAM runs at 5200 | At most 7.7% | The module is rated for 5600, and [Lenovo's data sheet](https://psref.lenovo.com/syspool/Sys/PDF/ThinkBook/ThinkBook_16_G7_IML/ThinkBook_16_G7_IML_Spec.PDF) lists DDR5-5600 for this model. May need a BIOS update |

## Small finds for the scripts and reports

- **Lenovo's mode can be read without administrator rights:** `reg query HKLM\SYSTEM\CurrentControlSet\Services\LITSSVC\LNBITS\IC\MMC`. Shortly before 07:00, `AutomaticModeSetting` was 2 and `CurrentSetting` 0, which means automatic ("Intelligent Cooling"). 1 and 1 is Battery Saving, 1 and 3 Extreme Performance. The meaning comes from [the code of a public tool](https://github.com/LenovoLegionToolkit-Team/LenovoLegionToolkit/blob/master/LenovoLegionToolkit.Lib/Features/ITSModeFeature.cs), not from Lenovo. In [Lenovo's guide for the previous model](https://download.lenovo.com/pccbbs/pubs/thinkbook_14_16_g6/html_en/EN/intro_its_mode.html), the automatic mode switches between the other two by itself.
- **Why the excluded first GPU run was faster (5.26 against 4.95):** probably a cooler board. In its second half, TZS1 was mostly at 58-60 °C, in the clean run at 62 °C. Background load does not explain it: at the same temperature, more load went with slower writing.
- **Record TZS1 with every speed,** and compare GPU runs only at similar values.

## Dropped

- **Short rests during long answers:** only 0-9% for plain writing, calculated from the logs, and the text would stutter.
- **Waking up the RAM with a helper thread** (the lead in my second version): the speed sinks gradually instead of jumping between fixed RAM speeds, and more CPU activity went with slower GPU writing.
- **Vulkan memory settings:** the source shows no effect on an integrated GPU.
- **Finer work slices or loading weights ahead on the CPU:** 3-10% on a cool laptop, needs a patch, and does not help hot RAM.
- **Lossless recompression** (2-3%), **compiler flags** (0-3%), **waiting threads** (0-3%).
- **Swapping between CPU and GPU to spread the heat:** both share the same RAM and board.

**On my own list, but already in the plan:** large pages (P5), the screen's RAM use (T11), the draft on the other chip (row 6), thread priority (row 26), splitting layers (row 1), leaving out the low-power cores (row 18), K3, and the second RAM module.
