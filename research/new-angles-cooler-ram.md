# Cooler RAM: can software avoid the slowdown by heat?

**State of 25 December 2026, 10:10 (UTC-5), after the long runs of E047:** 25 minutes of writing without a break, one run per setup, in one night. The question: can the same bytes be read from the RAM with less heat, or can the slowdown on the warm laptop ([stops.md](stops.md)) be avoided, with software alone? The laptop: Core Ultra 7 155H, one stick of 32 GB DDR5-5200, Windows 11.

**Marks:** [D] documented by the maker, [M] measured by others, [H] measured on this laptop, [C] own calculation or conclusion, [G] guess. Speeds are for the 9B with one RAM stick. [stops.md](stops.md) explains the words pass, round, slot, helper and default. *GB/s* means read and written together.

## Answer first

- **Measured: in long runs, the RAM lets less through for every setup, at an unchanged clock.** While the RAM was busy, the clock showed 5200 MT/s in 99.9% of the readings, although 35% (default) to 70% (DFlux) of them lay below 22.3 GB/s. [H] This page's first guess, a fall to 3200 MT/s, is refuted (E100).
- **Measured: how much gets through depends on who reads.** 22.7 GB/s for the processor alone, 20.9 for the default, 19.9-20.2 with a helper. The processor later fell to a second level, 18.8 GB/s ([section 7](#7-what-limits-the-traffic-while-the-clock-stays-the-same)). [H]
- **Most likely, the memory controller holds back the traffic because of heat** (80%). [G] The temperature of the RAM cannot be read here.
- **Can software avoid it? Probably not by much.** Another reading order was calculated to allow 0-4% more traffic, steady slower reading and pauses nothing. [C] One new hint speaks for more: the processor gets 14% more through than DFlux does. If that comes from its reading order, a better order for the graphics unit would be worth looking for (test 2). [G]
- **Less heat from the chip may help more.** With the chip at 18 W, the RAM let 26 GB/s through, at 23 W only 20-21. [H] Whether the heat is the reason is the question of E108, and E110 tests ways to make less of it.
- **What has worked elsewhere lies outside of software:** heat pads, and a little with a faster fan (section 4). Here, that would help every setup, and helpers most. [C]
- **The way to look:** an ordinary program can read the RAM's clock and traffic through an Intel driver that is already installed. [H] [ram_clock.py](ram_clock.py) logs both beside the tests.

## 1. What slows the RAM down

### Known

- **The processor's own firmware watches the RAM's temperature.** Intel's datasheet for this processor: it reads the temperature that the RAM chips report (registers MR4 or MPR), takes the hottest one and smooths it. The refresh rate follows by itself. Traffic can be limited to "a percentage bandwidth target at the current operating frequency". No temperature, percentage or rhythm is given. [D, [Intel](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/intel-memory-thermal-management/)]
- **Both kinds of control exist:** closed loop, with a real temperature sensor, and open loop, with an estimate from the traffic, which "may result in the iMC throttling more often than necessary". The same page says that MR4 is used only for LPDDR memory, which contradicts the datasheet. Which kind is active here: not found. [D, [Intel, register DDR_PTM_CTL](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/-ddr-ptm-ctl-0-0-0-mchbar-pcu-offset-5880/)]
- **The limit in degrees is published only for the next generation:** 85 °C by default in the Core Ultra 200V. [D, [Intel, DDR_THERM_CONTROL](https://edc.intel.com/content/www/us/en/design/publications/core-ultra-processors-series-2-cfg-and-mem-registers/-ddr-therm-control-0-0-0-mchbar-pcu-offset-5e88/)] For the 155H: not found.
- **DDR5 chips report steps, not degrees:** 80, 85, 90 and 95 °C, renewed at least every 32 ms. Above 85 °C, they need twice the refresh. At 95 °C, the system should slow down, and the step at 80 °C lets it act early. [D, [SK hynix, section 4.14](https://atta.szlcsc.com/upload/public/pdf/source/20260310/4BFD91D0A9E0136810A4E47B630224DF.pdf)]
- **The module has a sensor of its own,** with at least 8 readings per second, so one every 125 ms or sooner. [D, [ABLIC](https://mouser.com/datasheet/2/1490/S34HTS08AB_E-3484086.pdf), one maker of such parts] That is the rhythm of the first slow level (125.4 ms), but no document links the two. The second level has another one, 129.6 ms. [H]
- **The RAM clock has four steps on this processor:** 3200, 4800, 5200 and 5600 MT/s for DDR5. The firmware chooses by traffic and waiting times. [D, [Intel](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/sagv-points/)] For a later chip family, Intel adds the system's power mode as a reason. [D, [Intel](https://edc.intel.com/content/www/us/en/design/platforms/core-processor-series-3-datasheet-volume-1-of-2/intel-system-agent-enhanced-speedstep-technology/)] That heat lowers the clock is written nowhere.
- **The same effect on another laptop:** a Framework 13 with an AMD processor falls from 68-69 to 45-55 GB/s once the hotter module reaches 79 °C or more, though not in every run. A sensor on the board showed about 20 °C less than the modules. [M, [report](https://github.com/FrameworkComputer/SoftwareFirmwareIssueTracker/issues/302)] The board sensor here shows 55-65 °C in the slow phase on the graphics unit and 70-74 °C on the processor alone. [H]

### What can be read here, found today [H]

Intel publishes which values this processor records ([intel/Intel-PMT](https://github.com/intel/Intel-PMT/blob/main/xml/MTL/0/mtl_aggregator.xml)) and how a program asks the driver for them ([compute-runtime, MIT licence](https://github.com/intel/compute-runtime/blob/master/level_zero/sysman/source/shared/windows/pmt/sysman_pmt_helper.h)). The driver, "Intel Platform Monitoring Technology", is installed on this laptop. One reading takes 6 µs and changes nothing. Section 6 has a short program.

| Value | What it showed between 03:53 and 04:00, no model running |
|---|---|
| Clock of the memory controller, which gives the RAM's rate | 98% of 3,366 readings at 5200 MT/s, 2% at 3200, four readings at 4800. The low stretches last 3-69 ms, without a rhythm of 125 ms |
| Bytes read and written | Works. One count is 16 bytes here (15.6 with a known amount), not 32 as in Intel's file. Quiet laptop: 1.2 GB/s read (0.8-2.0), 0.25 GB/s written |
| "Current DRAM temperature" | **Probably not the module's.** It rose from 50 to 57 °C in 30 s of processor load, in step with the sensors inside the chip |
| Limits by chip power | Work |
| Sleep states of the RAM, overheating of the voltage regulator | Always 0, so perhaps not supported |

Not possible without a further driver: the module's own sensor. Windows has a counter for the RAM's power, but it always shows 0 W. No memory sensor appears among the devices or thermal zones. [H]

**The trigger** is most likely the RAM's temperature ([section 7](#7-what-limits-the-traffic-while-the-clock-stays-the-same)). An estimate instead would count traffic and opened rows: Intel's firmware package for this generation has default weights of 172 for opening a row, 212 for a read and 221 for a write. [D, [Intel, in coreboot](https://raw.githubusercontent.com/coreboot/coreboot/main/src/vendorcode/intel/fsp/fsp2_0/meteorlake/x86_64/FspmUpd.h)]

## 2. How the RAM's power depends on the way of reading

The RAM opens a row, reads from it in pieces of 64 bytes and closes it. Calculated from Micron's currents for a 16 GB module, DDR5-4800, typical temperature ([table 4](https://assets.sourcengine.com/datasheets/81061ff6-aef7-40aa-8126-29749675f93e.pdf)), doubled for the two ranks of the 32 GB stick:

| Part | Power at 24.5 GB/s, the hot average | Changes with the order? |
|---|---|---|
| Standby | about 1.1 W | no |
| Refresh | 0.26 W, twice that above 85 °C | no |
| Reading, 64 mW per GB/s | 1.6 W | no |
| Opening rows | 0-1.3 W | **yes** |

- **Opening a row costs 16-81% as much as reading 64 bytes:** 16% (Micron module), 24% (SK hynix chip), 53% ([Micron chip, maximum values](https://mouser.com/datasheet/2/671/MICT_S_A0018365447_1-3554795.pdf)), 81% (Intel's weights). The first three compare two standard currents: reading from open rows, and one opening for every 64 bytes. [C from D]
- **Real chips probably need less.** On 50 modules with DDR3L, opening rows took only 40-45% of the datasheet's current. [M, [Ghose et al. 2018](https://arxiv.org/abs/1807.05102)] No such measurement was found for DDR5.
- **Writing costs about 1.5 times as much per byte as reading** (same Micron table). Hardly matters here, because writing texts consists almost only of reads.
- **The content counts, too:** on those DDR3L modules, reading only ones took 39% more power than only zeros. Not usable without storing the weights differently.

**What an ideal order would save (calculated):**

| Pieces of 64 bytes read per opened row today | Less heat at the same traffic | More traffic at the same heat |
|---|---|---|
| 1, the worst case | 8-30% | 16-81% |
| 4 | 2-10% | 4-20% |
| 16 | 1-3% | 1-5% |

**Which line applies cannot be read here.** Two hints:

- **For the lower end:** the hot series of 24 December already contains two orders. Passes of 4 tokens read about 1,024 rows of a matrix at once, passes of 1 token about 512 (corrected on 26 December 2026: in the official engine, that holds for only 35% of the bytes, the other 65% are read with 2,048). Their hot traffic differs by 1-2%, and most of that comes from extra bytes. Forcing the other program on 1-token passes gave 2.5-5% less, with one run each and 2% noise. [H] So between these two orders, 0-3% is likely.
- **For more:** the stick can keep at most 128 rows of 4 KB open, so 512 KB (calculated from the DDR5 layout). 512 rows of a matrix are already 1.2 MB, so rows are probably opened again and again. And in round 3, with the free memory in small pages, slow slots came more often although less was read per second. That fits about 10% more heat per byte, if everything else was equal. [C]

## 3. Settings of llama.cpp, and steady slower reading

| Setting | What it changes | Effect |
|---|---|---|
| `GGML_VK_FORCE_MMVQ=1`, official | 1-token passes: about 1,024 instead of 512 rows at once (corrected on 26 December 2026: 512 holds for only 35% of the bytes of the official engine) | 3% slower on the hot laptop (E023) |
| `GGML_VK_DISABLE_MMVQ=1`, official | Passes of 2-8 tokens use the other program | Planned as E060 |
| `GGML_VK_PREFER_HOST_MEMORY`, `GGML_VK_SUBALLOCATION_BLOCK_SIZE`, official | Where the weights lie, not the order within a matrix | Not tried |
| `GGML_VK_RM_KQ`, `GGML_VK_MMV_LARGE_M`, own build | 1 token: about 256, 512 or 2,048 rows at once | Test 2 |
| `GGML_VK_RM_KQ_INT=2` with `GGML_VK_MMVQ_LARGE_M=12288` (P7), own build | 8 tokens: about 512 instead of 1,024 rows at once | 8% shorter passes when cool. Hot: E089-E093 |

All rows at once are worked out from the source code. **No switch was found that limits the traffic per second.**

**Steady slower reading does not pay** for the default. Fast and slow slots mixed deliver 24-25 GB/s of weights. 5.1 GB per token at 24.5 GB/s take 208 ms, and 207-213 ms were measured in the long runs. Reading steadily at the same average heat gives -2 to +2.5%, because a byte costs about the same energy at either speed and standby goes on in both cases. [C] With a helper, there is nothing to win at all: 83-89% of its time is slow anyway. [H]

**Less traffic from elsewhere does help:** 1 GB/s that nobody else reads is 4% more for the default on the hot laptop, and 5% more for a helper. The screen should need 0.55 GB/s (1920 x 1200 pixels, 4 bytes, 60 times per second). [C]

In a study with servers, software cooled the RAM better than the built-in limiter and won 7-15% on average, by saving cache misses and heat from the processor. [M, [Lin et al. 2008](https://home.engineering.iastate.edu/zzhang/publications/tr08-sigm-mem_thermal.pdf)] That does not carry over: here, nearly all traffic is needed.

## 4. By hand, outside of software

- **Heat pads between the RAM chips and metal.** On the Framework 13, two runs of one hour then stayed at about 83 GB/s without any slowdown, and the hotter module at 75.5 °C ([report](https://github.com/FrameworkComputer/SoftwareFirmwareIssueTracker/issues/302)). Here, a laptop that keeps the pace of its first 3 minutes would write about 26% faster with the default, 30% with DFlash and 35% with DFlux. So the speedup would grow, too. [C, from the long runs in [stops.md](stops.md)] The case has to be opened.
- **More air.** The Framework's fan at full speed gave about 10% more traffic, and the slowdown stayed (same report). A stand or an outside fan: no figure for RAM found.
- **A second stick.** Twice the theoretical bandwidth, 83.2 instead of 41.6 GB/s, and half the traffic per stick at the same speed. The laptop has two slots ([Lenovo](https://psref.lenovo.com/syspool/Sys/PDF/ThinkBook/ThinkBook_16_G7_IML/ThinkBook_16_G7_IML_Spec.PDF)). It would also end the question of this project, which is about one stick.

## 5. Tests, best first

All limits were fixed at 04:00, before any test. Test 1 is done, test 4 is dropped. Tests 2 and 3 need an open lid, the charger and a quiet laptop, and test 2 a hot one.

**Test 1. The RAM's clock while the laptop gets slow: done (E100). The lower clock is refuted.**
- Expected: 3200 MT/s in at least 90% of the readings within slow slots (85%), or a constant 5200 with the traffic down to about 19 GB/s (10%).
- **The limit that ends the idea:** at least 50 slow slots recorded, and fewer than 10% of the readings within them below 5200.
- **Measured:** 843 slow stretches, most of them one slot long. 1 of 1,744 readings within them was below 5200. The traffic fell to 20.9 GB/s. [H]
- **The long runs confirm it:** 5200 MT/s in 99.9% of the readings of all five, in the slow ones, too. [H]

**Test 2. Same bytes, other order. 10 minutes.**
- Run on the hot laptop, own build: 1-token passes in turns of 50 s, six turns each, with `GGML_VK_RM_KQ=1` (about 256 rows at once) and `GGML_VK_MMV_LARGE_M=1` (about 2,048). Compare the GB/s over whole turns.
- Expected: less than 3% apart (70%), 3-6% (20%), more (10%).
- **New since the long runs: compare the height of the slow level as well.** The log shows it to about 0.2 GB/s (1%), and it differed between readers by up to 14%. For the default, it is 20.9 GB/s. [H]
- **Ends the idea of a cooler order:** less than 3% between the two.
- Brings: 0-4% per token or round in long texts.

**Test 3. How much does the screen read? 3 minutes, no model.**
- Run: the reader for one minute each with the screen on, off and on again.
- Expected: 0.3-0.6 GB/s less with the screen off (60%), under 0.3 (25%), more (15%).
- **Ends it:** less than 0.5 GB/s, because that is worth 2% at most. Otherwise one pair of runs on the hot laptop, 5 minutes.
- Brings: 1-3% for every setup alike, so no larger speedup.

**Test 4. Does the power mode of Windows change the clock's rule? Dropped,** because the clock stays the same under load. Row 4 of the plan measures the power mode anyway.

## 6. The reader

Tested on 25 December at 04:00 as an ordinary program. The version in use is [ram_clock.py](ram_clock.py). The short one below prints time, MT/s, GB/s read, GB/s written and four temperatures of the chip (hexadecimal, one byte each). Region 0 is the one with the number 0x130670b2 on this laptop; a driver update may change that.

```python
import ctypes as C, struct, time
from ctypes import wintypes as W
k, cfg = C.WinDLL("kernel32", use_last_error=True), C.WinDLL("cfgmgr32")
k.CreateFileW.restype = W.HANDLE
guid = struct.pack("<IHH8B", 0x3dfb2563, 0x5c44, 0x4c59, 0x8d, 0x80, 0xba, 0xea, 0x7d, 0x06, 0xe6, 0xb8)
n, got, out = W.ULONG(), W.DWORD(), C.create_string_buffer(4)
cfg.CM_Get_Device_Interface_List_SizeW(C.byref(n), guid, None, 0)
path = C.create_unicode_buffer(n.value)
cfg.CM_Get_Device_Interface_ListW(guid, None, path, n, 0)
h = W.HANDLE(k.CreateFileW(path, 0x80000000, 3, None, 3, 0, None))  # opens for reading only

def field(i):  # 32-bit field i of region 0 (0x130670b2)
    if not k.DeviceIoControl(h, 0x99984008, struct.pack("<4I", 0, 0, i, 1), 16, out, 4, C.byref(got), None):
        raise C.WinError(C.get_last_error())
    return struct.unpack("<I", out.raw)[0]

RATE = {24: 3200, 36: 4800, 72: 4800, 78: 5200}  # MT/s: controller clock in steps of 33.3 MHz, times 4 or 2
old, t = (field(504), field(502)), time.perf_counter()
while True:
    time.sleep(0.01)
    new, u, step = (field(504), field(502)), time.perf_counter(), field(23) >> 16 & 255
    read, written = ((b - a) % 2**32 * 16 / 1e9 / (u - t) for a, b in zip(old, new))
    print(f"{time.time():.3f},{RATE.get(step, step)},{read:.1f},{written:.1f},{field(38):08x}", flush=True)
    old, t = new, u
```

## 7. What limits the traffic while the clock stays the same?

**State of 25 December 2026, 10:10 (UTC-5).** Measured [H] means here: the log of the RAM beside the timed runs of one night (E047), one value every 51 ms, other programs included (about 1.4 GB/s at rest). The table by setup is in [stops.md](stops.md#what-limits-the-traffic-measured-in-one-night). This section has the reasons and the sources.

**In short:** for 125 ms at a time, less traffic gets through, whoever reads. Most likely (80%), the memory controller does that because the RAM chips get hot. Nothing shows this directly without administrator rights. On the hottest laptop, a second limit comes on top. No pattern of reading and resting gets around it.

**What the log shows**

- **For the default, full speed is about 34 GB/s, a slow slot has 20.9.** That is 62% of the full speed and 50% of the theoretical 41.6 GB/s. The counter is certain to about 2.5%. [H]
- **The height depends on the reader:** 22.7 GB/s for the processor, 20.9 for the default, 20.2 for DFlash and 19.9 for DFlux. [H]
- **It builds up over minutes.** From a cool start and without breaks, the full speed lasts 3 minutes with the default, 3.4-3.6 with a helper and 5.8 with the processor. [H]
- **The chip's own temperature is not the trigger.** In short answers, its sensors stayed at 60-62 °C while the slow slots of the default grew from none to half of the time. Beside the helpers, they showed up to 68 °C without slow slots. [H]
- **Past traffic alone explains single runs, but not all of them together.** For the default in short answers, an average over 45 s (two thirds) and 450 s (one third) with a limit of 25.8 GB/s put 96% of the half seconds on the right side. [C] In the long runs, the first slow slots came at averages from 22.4 GB/s (DFlux) to 26.6 (default). [H]

**1. Which mechanism**

| Candidate | Documented | Does it fit? | Chance [G] |
|---|---|---|---|
| **Heat limit in the memory controller** | For this chip: "a percentage bandwidth target" ([section 1](#known)) and budgets for the states WARM and HOT ([D](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/-ddr-ptm-ctl-0-0-0-mchbar-pcu-offset-5880/)). In an older firmware package, they are in watts with an estimate and in degrees with a sensor ([D](https://raw.githubusercontent.com/intel/FSP/master/CoffeeLakeFspBinPkg/Include/FspmUpd.h)) | It hits everybody, and more heat came with less traffic. The different heights fit if the budget also counts opened rows. No document names the rhythm | 80% |
| Slower fabric, the connection between the parts of the chip | Its clock follows the use of the RAM ([D](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/intel-system-agent-enhanced-speedstep-technology/)). Heat is not mentioned | Open, because its clock was not logged in that night. Newer logs contain it | 15% |
| Limiter in the graphics unit | All published ones lower its clock ([D](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/gt-performance-limit-reasons-gt-perf-limit-reasons-0-0-0-mchbar-pcu-offset-5900/)) | **Refuted:** the processor alone is limited on the same beat, while the graphics unit rests [H] | 0% |
| Limit on the RAM's power, or something else | On this chip, the first one lowers the clock of the graphics unit (same page as in the line above) | That clock stays at 1,950 MHz [H] | 5% |

**Rather a real temperature than an estimate from traffic** (about 85%) [G]. The rule in part 3 says so, and in an earlier run on a hotter board, far more slots of the same default were slow. [H] On this chip, a register holds the step that the RAM chips report, "used to determine the required refresh rate and thermal conditions of the DRAMs", also with DDR5 ([D](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/rank-temperature-rank-temperature-0-0-0-mchbar-offset-e424/)). Within 125 ms, the chips can change by up to 0.2 °C, enough to cross a step to and fro. The whole stick changes by only about 0.01 °C, so its own sensor hardly sets this rhythm. [C, rough]

**There is a second level below the first [H].** The processor fell from 22.7 to 18.8 GB/s from minute 13 on. DFlux fell from 19.9 to 17.2 for 33 s in all, while another program was busy and in the minute after it. The default never got there. In both cases, the first level had been on nearly all the time.

- **WARM and HOT would fit:** each has a threshold and a budget of its own, so HOT can allow less ([D](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/-ddr-ptm-ctl-0-0-0-mchbar-pcu-offset-5880/)). The values of this laptop are not published. By the firmware package for this chip, the thresholds are predefined and the budgets follow from the memory, unless the maker sets them ([D](https://github.com/coreboot/coreboot/blob/main/src/vendorcode/intel/fsp/fsp2_0/meteorlake/x86_64/FspmUpd.h)).
- **But the second level has a clock of its own:** its changes follow 129.6 ms, those of the first one 125.4 ms. [H] So two limiters side by side are more likely than two steps of one. [G] Intel names three sources for such a limit: a temperature sensor, an estimate from the commands, and an outside sensor (same page).
- **Twice the refresh is too little:** it costs up to 8% more of the bandwidth [C], and the second level is 14-17% lower.

**2. A counter without administrator rights: none found**

- **None of the four telemetry regions** has a field for a limit, a budget or a thermal state of the RAM ([D](https://github.com/intel/Intel-PMT/tree/main/xml/MTL)), only the doubtful "DRAM temperature" from section 1. In Intel's library for graphics drivers, all flags for a limited memory are "Deprecated / Not-supported" ([D](https://github.com/intel/drivers.gpu.control-library/blob/master/include/igcl_api.h)).
- **The right counter exists in the 6th generation:** how long the memory controller has blocked traffic because of heat, in steps of 1/1024 s, at offset 58C8h ([D, read only as an excerpt](https://www.intel.com/content/dam/www/public/us/en/documents/datasheets/desktop-6th-gen-core-family-datasheet-vol-2.pdf)). Reading it takes a driver with administrator rights, and Intel's public list for this chip does not contain it.
- **Indirect signs that newer logs contain,** all in region 0: field 25, bits 16-23 (clock of the fabric, in steps of 100 MHz), and the 64-bit counters 280, 290 and 298 (how long heat, power or current held back the graphics unit). Two more, 422 and 424, should count the traffic of its part of the chip, but stay at 0 here. [H]

**3. Who is limited, and by what.** These limits were fixed at 06:00, before the first long run had ended. [ram_rules.py](ram_rules.py) applies them. "Slow readings" lie between 19.5 and 22.3 GB/s:

| Question | Where to look, and what it means | Result [H] |
|---|---|---|
| Everybody, or only the graphics unit? | `server-cpu` after 5 minutes of writing. At least 10% slow readings: everybody. Under 1%: only the graphics unit | **Everybody:** 10.8%. This window caught only the edge of the first level. Counted by the levels themselves, 100% of the readings were slow in minutes 12 to 15, and 92% in the last 10 minutes |
| Does only traffic count? | Last 10 minutes of a helper against the default. Within 3%: yes. 4-10% less: computing heats as well. Above 28 GB/s: helpers escape the limit | **No verdict by these limits:** DFlash has 21% less, DFlux 24%. So traffic alone does not decide, by far more than expected |
| Heat or an estimate? | The average over 45 and 450 s at the first slow readings. 25.8 ± 0.5 in every run: an estimate from traffic. Lower on a hotter laptop: a real temperature | **A real temperature:** DFlux 22.4 GB/s at 61 °C, DFlash 24.0 at 60, processor 25.8 at 70, default 26.2 and 26.6 at 56 °C (sensor TZS1). The processor does not fit well into this order |
| Which kind of ceiling? | 20.9 for all: a fixed share of the bandwidth. About 18.5 with helpers: a share of a program's own traffic. Another level with the processor: a power budget, which also counts opened rows | **A power budget,** by the processor's 18.8 GB/s in the last 10 minutes. A look at all levels agrees that it is no fixed share, but a limit on time would fit as well ([stops.md](stops.md#what-limits-the-traffic-measured-in-one-night)) |

**Expected at 06:00, and missed for the helpers:** the same limit for all, 25.8-26.8 GB/s, so 2.65x with DFlash and 3.0x with DFlux, and the first slow slots after 3-4 minutes with the default and about 10 with a helper. **Measured:** the default came as expected, with 4.76 and 4.70 tok/s and slow slots after 3 minutes. The helpers got 2.12x and 2.20x, had slow slots after 3.5 minutes, and were allowed a fifth less traffic than the default.

- **In long runs, the RAM sets the pace for every setup [C].** So the speedup is the ratio of the bytes per token, 2.7x with DFlash and 3.1x with DFlux, times the traffic allowed to a helper compared with the default, about 0.8.
- **Saved bytes count in full (N10, N19), less computing only through its heat (P7).** What these are: [stops.md](stops.md).
- **Cooling raises the level for everybody.** Helpers gain most, because nearly all of their time is slow.

**4. Reading and resting: no pattern brings more**

- **Rests of seconds, with the default:** 5.5 s and then 22 s at full speed (24 December) make 27.0 GB/s on average, 6 s and then 15-20 s (25 December) make 24-26 [C]. Without a rest, it was 26.8. Whole cycles had 26.9 GB/s with 6 s between the answers and 24.9 with 11-14 s [H].
- **Rests of a few ms within a round: 0%, at most +0.3% [C].** The limit weighs the last 45 s and more, so it only sees the average. With heat, even reading is the best case, and switching between slow and fast slots loses almost nothing against it.
- **Computing without reading takes no extra time in long runs, but its heat does harm [C].** With DFlux, the bytes of a round need about 341 ms, its work 237. More heat could push the RAM to its second level, and every round would take about 18% longer.
- **A limit that looks at a few seconds alone would have been a way out.** Helpers read only 28-29 GB/s at full speed, and still they were slow after 3.5 minutes. So there is none. [H]
