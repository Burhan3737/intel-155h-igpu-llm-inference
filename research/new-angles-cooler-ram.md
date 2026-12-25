# Cooler RAM: can software avoid the slowdown by heat?

Written on 25 December 2026 at about 04:00 (UTC-5), before any of the tests below. The question: can the same bytes be read from the RAM with less heat, or can the slowdown on the warm laptop ([stops.md](stops.md)) be avoided, with software alone? The laptop: Core Ultra 7 155H, one stick of 32 GB DDR5-5200, Windows 11.

**Marks:** [D] documented by the maker, [M] measured by others, [H] measured on this laptop, [C] own calculation or conclusion. Speeds are for the 9B with one RAM stick.

## Answer first

- **Probably not by much.** Another reading order would allow 0-4% more traffic on the hot laptop, steady slower reading nothing. The range from datasheets alone is far wider, because one number is missing: how often a row of the RAM is opened (section 2). [C]
- **The most useful find is a way to look instead of guessing.** The clock of the RAM and all RAM traffic can be read on this laptop, by an ordinary program without administrator rights, through an Intel driver that is already installed. [H] So far, [stops.md](stops.md) says that this is impossible.
- **The clock really switches between 5200 and 3200 MT/s here.** [H] 3200 / 5200 = 61.5%, and in a slow slot the RAM delivers 61-62%. Seen so far only with no model running, never yet in a slow slot.
- **Best test: record this clock while the laptop gets hot and slow.** It brings no speed by itself, but it shows the cause directly, and it can run beside a test that is already planned.
- What has worked elsewhere lies outside of software: heat pads, and a little with a faster fan (section 4). Here, that would make the default faster, not the speedup larger. [C]

## 1. What slows the RAM down

### Known

- **The processor's own firmware watches the RAM's temperature.** Intel's datasheet for this processor: it reads the temperature that the RAM chips report (registers MR4 or MPR), takes the hottest one and smooths it. The refresh rate follows by itself. Traffic can be limited to "a percentage bandwidth target at the current operating frequency". No temperature, percentage or rhythm is given. [D, [Intel](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/intel-memory-thermal-management/)]
- **Both kinds of control exist:** closed loop, with a real temperature sensor, and open loop, with an estimate from the traffic, which "may result in the iMC throttling more often than necessary". The same page says that MR4 is used only for LPDDR memory, which contradicts the datasheet. Which kind is active here: not found. [D, [Intel, register DDR_PTM_CTL](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/-ddr-ptm-ctl-0-0-0-mchbar-pcu-offset-5880/)]
- **The limit in degrees is published only for the next generation:** 85 °C by default in the Core Ultra 200V. [D, [Intel, DDR_THERM_CONTROL](https://edc.intel.com/content/www/us/en/design/publications/core-ultra-processors-series-2-cfg-and-mem-registers/-ddr-therm-control-0-0-0-mchbar-pcu-offset-5e88/)] For the 155H: not found.
- **DDR5 chips report steps, not degrees:** 80, 85, 90 and 95 °C, renewed at least every 32 ms. Above 85 °C, they need twice the refresh. At 95 °C, the system should slow down, and the step at 80 °C lets it act early. [D, [SK hynix, section 4.14](https://atta.szlcsc.com/upload/public/pdf/source/20260310/4BFD91D0A9E0136810A4E47B630224DF.pdf)]
- **The module has a sensor of its own,** with at least 8 readings per second, so one every 125 ms or sooner. [D, [ABLIC](https://mouser.com/datasheet/2/1490/S34HTS08AB_E-3484086.pdf), one maker of such parts] That is the rhythm of the slow slots (125.4 ms), but no document links the two.
- **The RAM clock has four steps on this processor:** 3200, 4800, 5200 and 5600 MT/s for DDR5. The firmware chooses by traffic and waiting times. [D, [Intel](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/sagv-points/)] For a later chip family, Intel adds the system's power mode as a reason. [D, [Intel](https://edc.intel.com/content/www/us/en/design/platforms/core-processor-series-3-datasheet-volume-1-of-2/intel-system-agent-enhanced-speedstep-technology/)] That heat lowers the clock is written nowhere.
- **The same effect on another laptop:** a Framework 13 with an AMD processor falls from 68-69 to 45-55 GB/s once the hotter module reaches 79 °C or more, though not in every run. A sensor on the board showed about 20 °C less than the modules. [M, [report](https://github.com/FrameworkComputer/SoftwareFirmwareIssueTracker/issues/302)] The board sensor here shows 55-62 °C in the slow phase. [H]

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

### Assumed

| Candidate | For and against | Chance [C] |
|---|---|---|
| **The clock falls to 3200 MT/s for one slot** | The depth fits, the step exists, and the clock does switch here. That heat is the reason is not documented | **85%** |
| The memory controller holds back a percentage of the traffic, at full clock | Documented for this chip. 61.5% would be a coincidence | 10% |
| Twice the refresh above 85 °C | A refresh takes 295 ns every 3.9 µs (SK hynix), so 8% of the time, and 15% when doubled. That cannot take away 38% | under 1% as the only cause |
| Something else, for example a limiter inside the graphics unit | Not ruled out by [stops.md](stops.md) | 5% |

**The trigger** is most likely the RAM's temperature or an estimate of it. Which of the two, and at which value, is open. An estimate would count traffic and opened rows: Intel's firmware package for this generation has default weights of 172 for opening a row, 212 for a read and 221 for a write. [D, [Intel, in coreboot](https://raw.githubusercontent.com/coreboot/coreboot/main/src/vendorcode/intel/fsp/fsp2_0/meteorlake/x86_64/FspmUpd.h)]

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

- **For the lower end:** the hot series of 24 December already contains two orders. Passes of 4 tokens read about 1,024 rows of a matrix at once, passes of 1 token about 512. Their hot traffic differs by 1-2%, and most of that comes from extra bytes. Forcing the other program on 1-token passes gave 2.5-5% less, with one run each and 2% noise. [H] So between these two orders, 0-3% is likely.
- **For more:** the stick can keep at most 128 rows of 4 KB open, so 512 KB (calculated from the DDR5 layout). 512 rows of a matrix are already 1.2 MB, so rows are probably opened again and again. And in round 3, with the free memory in small pages, slow slots came more often although less was read per second. That fits about 10% more heat per byte, if everything else was equal. [C]

## 3. Settings of llama.cpp, and steady slower reading

| Setting | What it changes | Effect |
|---|---|---|
| `GGML_VK_FORCE_MMVQ=1`, official | 1-token passes: about 1,024 instead of 512 rows at once | 3% slower on the hot laptop (E023) |
| `GGML_VK_DISABLE_MMVQ=1`, official | Passes of 2-8 tokens use the other program | Planned as E060 |
| `GGML_VK_PREFER_HOST_MEMORY`, `GGML_VK_SUBALLOCATION_BLOCK_SIZE`, official | Where the weights lie, not the order within a matrix | Not tried |
| `GGML_VK_RM_KQ`, `GGML_VK_MMV_LARGE_M`, own build | 1 token: about 256, 512 or 2,048 rows at once | Test 2 |
| `GGML_VK_RM_KQ_INT=2` with `GGML_VK_MMVQ_LARGE_M=12288` (P7), own build | 8 tokens: about 512 instead of 1,024 rows at once | 8% shorter passes when cool. Hot: E089-E093 |

All rows at once are worked out from the source code. **No switch was found that limits the traffic per second.**

**Steady slower reading does not pay.** Fast and slow slots mixed deliver 24-25 GB/s. 5.1 GB per token at 24.5 GB/s take 208 ms, and 202-209 ms were measured. Reading steadily at the same average heat gives -2 to +2.5%, because a byte costs about the same energy at either speed and standby goes on in both cases. [C] E096 and E097 already test this, so it gets no test here.

**Less traffic from elsewhere does help:** 1 GB/s that nobody else reads is 4% more for the model on the hot laptop. The screen should need 0.55 GB/s (1920 x 1200 pixels, 4 bytes, 60 times per second). [C]

In a study with servers, software cooled the RAM better than the built-in limiter and won 7-15% on average, by saving cache misses and heat from the processor. [M, [Lin et al. 2008](https://home.engineering.iastate.edu/zzhang/publications/tr08-sigm-mem_thermal.pdf)] That does not carry over: here, nearly all traffic is needed.

## 4. By hand, outside of software

- **Heat pads between the RAM chips and metal.** On the Framework 13, two runs of one hour then stayed at about 83 GB/s without any slowdown, and the hotter module at 75.5 °C ([report](https://github.com/FrameworkComputer/SoftwareFirmwareIssueTracker/issues/302)). Here, no slow slots at all would mean 6.1 instead of 5.0 tok/s for the default, but only about 4% more with DFlash, so a smaller speedup ([stops.md](stops.md)). The case has to be opened.
- **More air.** The Framework's fan at full speed gave about 10% more traffic, and the slowdown stayed (same report). A stand or an outside fan: no figure for RAM found.
- **A second stick.** Twice the theoretical bandwidth, 83.2 instead of 41.6 GB/s, and half the traffic per stick at the same speed. The laptop has two slots ([Lenovo](https://psref.lenovo.com/syspool/Sys/PDF/ThinkBook/ThinkBook_16_G7_IML/ThinkBook_16_G7_IML_Spec.PDF)). It would also end the question of this project, which is about one stick.

## 5. Tests, best first

The limits are fixed now. All tests need an open lid, the charger and a quiet laptop, and tests 1, 2 and 4 a hot one. Test 1 comes first, because its reader makes the others shorter.

**Test 1. The RAM's clock while the laptop gets slow. 8 minutes, no extra time.**
- Run: `python -I -B research\stops.py decide` (E095, already planned), beside it the reader from section 6, one reading every 10 ms. No new build.
- Expected: in at least 90% of the readings within slow slots, the clock shows 3200 (85%). If it stays at 5200 and only the traffic falls to about 19 GB/s, the memory controller holds it back (10%).
- **Ends the idea of the lower clock:** at least 50 slow slots recorded, and fewer than 10% of the readings within them below 5200. Anything between 10% and 90% is undecided: one repeat, then open.
- Brings: no speed. But the cause, the real traffic of every later run, and shorter tests, because the share of slow time can be read directly. Chance that it leads to a software cure: about 10%.

**Test 2. Same bytes, other order. 10 minutes.**
- Run on the hot laptop, own build: 1-token passes in turns of 50 s, six turns each, with `GGML_VK_RM_KQ=1` (about 256 rows at once) and `GGML_VK_MMV_LARGE_M=1` (about 2,048). Compare the GB/s over whole turns.
- Expected: less than 3% apart (70%), 3-6% (20%), more (10%).
- **Ends the idea of a cooler order:** less than 3% between the two.
- Brings: 0-4% per token or round in long texts.

**Test 3. How much does the screen read? 3 minutes, no model.**
- Run: the reader for one minute each with the screen on, off and on again.
- Expected: 0.3-0.6 GB/s less with the screen off (60%), under 0.3 (25%), more (15%).
- **Ends it:** less than 0.5 GB/s, because that is worth 2% at most. Otherwise one pair of runs on the hot laptop, 5 minutes.
- Brings: 1-3% for every setup alike, so no larger speedup.

**Test 4. Does the power mode of Windows change the clock's rule? 10 minutes.**
- Run on the hot laptop: 1-token passes, switching between "Balanced" and "Best performance" every 100 s, with the reader. Restore "Balanced" afterwards. Can be part of row 4 of the plan.
- Expected: less than 3% difference in traffic (85%), because heat most likely decides.
- **Ends it:** less than 3%.
- Brings: probably nothing. If the slow slots vanished (about 3%), the default would gain up to 20%.

## 6. The reader

Tested on 25 December at 04:00 as an ordinary program. It prints time, MT/s, GB/s read, GB/s written and four temperatures of the chip (hexadecimal, one byte each). Region 0 is the one with the number 0x130670b2 on this laptop; a driver update may change that.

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
