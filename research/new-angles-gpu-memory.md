# How the graphics unit gets its memory, and whether that can be better

25 December 2026, from 03:20 (UTC-5), written before any of the tests below ran. **Question:** some runs are 4-16% slower from their first second to their last ([stops.md](stops.md), "Round 3 of the official session"). Is the way Windows hands out memory to blame, can it be made reliably good, or even better than normal?

This report rests on sources, a few settings of the laptop and small trials with memory. No engine ran for it. Laptop: Core Ultra 7 155H, one 32 GB DDR5-5200 stick, Windows 11 (`dxgmms2.sys` 10.0.26100.10248), graphics driver 32.0.101.8508, llama.cpp b13683.

## In short

- **One test is worth its two minutes (Test 1):** break the free RAM into small pieces on purpose, time the model, fill the RAM once, time again. That tests the cause and the remedy together. So far, neither is proven.
- **Better than normal: unlikely, about 5%.** If small pages explain the slow runs, the normal ones already have large pages, and even larger ones would add about 1% (calculated, section 3). No switch of the official engine changes the kind of memory here (section 2).
- **Windows counts its free RAM by the size of the pieces.** That should be the most direct sign of a bad state before a run, but only administrators can record it (section 4, Test 2).

## 1. Page sizes

A page is the unit in which memory is handed out. For each one, the graphics unit has to look up where it lies in the RAM. The weights, 4,861 MiB, are 1.24 million pages of 4 KB, 78,000 of 64 KB or 2,430 of 2 MB (calculated).

**Windows**

- **Microsoft's documents contradict each other.** "System memory is always managed in 4-KB pages", says the one on [GPU addresses](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/gpu-virtual-address). By another, there have been 64 KB pages since Windows 10 version 1607, which help "especially" graphics units that share the RAM with the processor ([WDDM 2.1](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/what-s-new-for-prior-wddm-2-x-versions)).
- **The driver says what it supports, Windows chooses.** The flags are called `SysMem64KBPageSupported`, `SysMemLargePageSupported` and `OpportunisticSysMem64KBPageSupported` ([list](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/d3dkmddi/ns-d3dkmddi-_dxgk_gpummucaps)). The last one has no description. Its name suggests 64 KB wherever it happens to be possible. Size and start of a block have to be multiples of 64 KB ([64 KB pages](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/support-for-64kb-pages)).
- **There seems to be a switch.** A contributor to an open driver for an AMD chip found, by taking nearly the same version of Windows apart: ordinary RAM gets 64 KB pages only if the undocumented registry value `Use64KPages` is 1 ([amdgpu-wddm, pull request 49](https://github.com/D-Ogi/amdgpu-wddm/pull/49), commit `6998e98b`). On this laptop, `dxgmms2.sys` contains the name, and the value is not set. So 4 KB may be the rule here, and more depends on what the driver can join.
- **Whole pieces come from a store.** If it is empty, Windows tries to build more, "which may take a long time" ([MmAllocatePagesForMdlEx](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-mmallocatepagesformdlex)). After long use, "the memory may have become fragmented" ([large pages](https://learn.microsoft.com/en-us/windows/win32/memory/large-page-support)). This fits the slow runs, where handing out the memory took 0.60-2.29 s instead of 0.30-0.41 s. But both texts are about drivers and programs in general. Whether Windows' graphics part gets its memory this way was not found.
- **Windows may also enlarge pages afterwards.** Its graphics part has trace events named `LargePageUpgrade`, with fields such as `NonContiguousBytes` and `NumBytesUpgraded` (7200-7209 of `Microsoft-Windows-DxgKrnl`, read on this laptop). A [list of an older version](https://github.com/repnz/etw-providers-docs/blob/master/Manifests-Win10-18990/Microsoft-Windows-DxgKrnl.xml) lacks them. No description was found.

**Intel**

- **On Linux, this chip uses 4 KB, 64 KB and 2 MB** ([i915_pci.c](https://github.com/torvalds/linux/blob/v6.12/drivers/gpu/drm/i915/i915_pci.c#L696-L763), `mtl_info`). In ordinary RAM, the driver turns 16 pages of 4 KB into one of 64 KB **if they lie side by side and start at a multiple of 64 KB** ([gen8_ppgtt.c](https://github.com/torvalds/linux/blob/v6.12/drivers/gpu/drm/i915/gt/gen8_ppgtt.c#L544-L571)), and the same goes for 2 MB. So the hardware can use whatever lies together.
- **On Windows,** Intel's libraries know 64 KB pages in ordinary RAM: [gmmlib](https://github.com/intel/gmmlib/blob/master/Source/GmmLib/Resource/GmmResourceInfoCommon.cpp) allows them if rounding up adds at most 10%, which holds for every block of weights, and the OpenCL runtime [has them on](https://github.com/intel/compute-runtime/blob/master/shared/source/os_interface/windows/os_interface_win.cpp) by default. The Vulkan driver is not open, so what it does on this chip was not found.
- A second translation by the IOMMU, a memory guard for devices, is probably not in play: the graphics driver has opted out ([value 1](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/devpkey-device-dmaremappingpolicy), read on this laptop).

**What small pages cost, measured by others**

| Where | Change | Effect |
|---|---|---|
| [Intel's Linux developers](https://github.com/torvalds/linux/commit/23dd74db02d75579d8d4eb0b88c7ad119e782269), integrated graphics of Tiger Lake | pages of 2 MB on | a memory test of reading 5-10% faster, one of blending 7% slower |
| [nvdriver-windows, pull request 74](https://github.com/nvdriver/nvdriver-windows/pull/74), RTX 5090, llama.cpp | from 4 to 64 KB | writing +9.7%, reading prompts +2.1% |

The second row has the pattern of the slow runs here: what waits for memory suffers, computing hardly does. **What one missed look-up costs on this graphics generation (Xe-LPG) was not found.** The closest figure: a trip to the RAM takes the graphics unit over 400 ns ([Chips and Cheese](https://old.chipsandcheese.com/2024/10/08/lunar-lakes-igpu-debut-of-intels-xe2-architecture/)).

## 2. How llama.cpp b13683 allocates the weights

- **In blocks of at most 1 GiB,** at least five for the 9B ([ggml-vulkan.cpp](https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L5717-L5726)). Each one is a plain Vulkan allocation, without a wish about page sizes. The weights are copied there, the file is never mapped.
- **In memory that the processor can see too, but does not cache** ([ggml-vulkan-buffers.cpp](https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp#L219-L256)). By `vulkaninfo`, this laptop has three kinds: 0 for the graphics unit only, 1 also visible to the processor, 2 also cached by it. The engine takes the first one that fits, number 1.

| Variable | Effect on this laptop, by the source code |
|---|---|
| `GGML_VK_PREFER_HOST_MEMORY` | none, number 1 again |
| `GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM`, `GGML_VK_ALLOW_SYSMEM_FALLBACK` | none, on shared memory the code never asks for them |
| `GGML_VK_SUBALLOCATION_BLOCK_SIZE` | size of the blocks in bytes, up to 4 GiB minus 64 KB with this driver. `GGML_VK_FORCE_MAX_ALLOCATION_SIZE` and `GGML_VK_FORCE_MAX_BUFFER_SIZE` only set upper limits |
| `GGML_VK_ENABLE_MEMORY_PRIORITY`, `GGML_VK_MEMORY_LOGGER` | who has to leave when memory runs out; a list of all allocations |

## 3. Can the normal state be improved?

**By larger pages: about 1% at most, calculated.** In the slowest run, passes took 16% longer, about 28 ms. If all its pages had 4 KB, one look-up would cost about 22 ns on average. At this price, 64 KB pages cost 1.7 ms per pass (1%) and 2 MB pages 0.05 ms. **If the slow runs have another reason, this calculation is void.** Then the normal state could run on small pages as well, and only then would there be 5-10% to gain, as in the table above. Three observations speak against that:

- The ten normal runs lie within 0.6% of each other, the eight slow ones anywhere from 4 to 16% above. That looks like one best state and many worse ones.
- From the same kind of memory, the graphics unit reads the word table at 34.0 GB/s in passes of 16 tokens. The processor alone reaches at most 33.7 with this one stick ([round-anatomy.md](round-anatomy.md)).
- Part of the gap to the 30 GB/s of a pass with 1 token is computing: the graphics unit unpacks only 51-54 billion weights per second.

## 4. Telling a good load from a bad one before the run

| Sign | Verdict |
|---|---|
| Time to hand out the memory | separates all old runs, but says nothing right after filling (0.47-0.71 s with normal passes, E099 in [stops.md](stops.md)), probably because freed pages have to be cleared first |
| Free RAM | too coarse. At 03:50, 19,495 MiB were "available", but only 13,811 of them empty, the rest held file data. The counter `\Memory\Free & Zero Page List Bytes` shows the second figure without special rights. **Worth logging before each load, because it costs nothing** |
| **Free pages by size:** small, medium, large, huge ([Microsoft's example](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/dtrace-etw)) | **probably the most direct sign,** event 12 of `Microsoft-Windows-Kernel-Memory`. Only administrators can record it (Test 2) |
| Asking for whole pieces of 64 KB ([`MEM_64K_PAGES`](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc2)) | **the candidate without special rights.** Windows silently takes small pages if the RAM is too fragmented. It does not tell, but whole pieces are written faster: in 0.55-0.75 of the time for ordinary pages (trials with 128-256 MiB, within an hour after the RAM had been filled). Test 1 shows whether this ratio rises in broken RAM |

**The probe before a run times one load, but the run uses another.** The check of the run's own passes covers this, though only afterwards. Ten requests for one token each, right after the engine has started, would show it within seconds, because the engine always reads the last 4 tokens of a prompt in a pass of their own ([stops.md](stops.md)).

## 5. Only assumed

- **That small pages cause the lasting slowdown:** about 70%, as in stops.md. Scattered pages might also use the RAM chips less well. Test 1 would hardly show that, because 15 of 16 neighbours stay together.
- **How the two slowdowns belong together:** if the model gets large pages from the start, nothing is slow, as in the 29 loads after the filling in E099. If it gets small ones, but Windows finds whole pieces, it enlarges them right after loading, and passes are slow only that long, as before the filling (4-5 s, with 4 W more chip power). If it finds none, they stay slow, as in round 3. The names of the trace events fit, nothing more is known.
- **That the Vulkan driver on Windows joins neighbouring pages** like the one on Linux.

## 6. Tests, best first

### Test 1: break the free RAM into pieces on purpose

**Command:** save the program below as `research\memory_break.py`, then run `python -B research\memory_break.py`. Official engine, five loads with 40 passes of 4 tokens each, about 2 minutes plus cooling. The program takes the free RAM in pieces of 64 KB, keeps 4 KB of each and gives back the rest. The last 2 GiB, which it leaves alone at first, are then held as well. About 16 GiB stay free, with hardly one whole piece. **Tested without an engine and with small sizes only.** It needs a quiet laptop. If the first load is above 176 ms, there is no verdict.

**What it can bring:** no higher speed than today's normal one, only certainty. So far, 8 of 18 runs were 4-16% too slow without warning, and filling the RAM against that would get a tested reason, or none.

| Outcome, by the measure of the [rule](../experiments/RULES.md#the-state-of-the-memory) for the last 20 passes | Chance | What follows |
|---|---|---|
| **Shown:** both loads in broken RAM at least 3% slower (180-203 ms instead of 172-175), both after filling at most 176 ms | 45% | The cause is tested, and filling before each run stays |
| Slow, but filling does not repair it | 5% | Filling is the wrong remedy. Next candidate: restarting Windows before a night of runs |
| **Idea ended:** both loads in broken RAM within 1% of the first one | 35% | Windows copes with such RAM, or small pages cost nothing here. Against the lasting slowdown, only the probe and the check after each run are left. If just the first 20 passes are slow, that explains the short slowdown of E099, and filling keeps its use against that one |
| Anything between | 15% | Open. No second try with other numbers |

**The ratio** from section 4 replaces the probe only if it is at least 0.15 higher in broken RAM than in both other states (30%). Otherwise it is dropped.

```python
"""Breaks up the free RAM on purpose. Reasons, predictions and limits: research/new-angles-gpu-memory.md. Never a published speed.
To end it within seconds: python -B engines/patches/passes.py stop"""
import ctypes, statistics, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import memory_pages as m

PLAIN, WHOLE, PIECE = 0x3000, 0x20403000, 65536  # ordinary pages; whole pieces of 64 KB, as far as Windows finds any
k = ctypes.WinDLL("kernelbase", use_last_error=True)
k.VirtualAlloc2.restype = ctypes.c_void_p
k.VirtualAlloc2.argtypes = [ctypes.c_void_p] * 2 + [ctypes.c_size_t] + [ctypes.c_uint32] * 2 + [ctypes.c_void_p, ctypes.c_uint32]
k.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]

def take(size, kind):
    start = k.VirtualAlloc2(None, None, size, kind, 4, None, 0)
    if not start:
        raise ctypes.WinError(ctypes.get_last_error())
    ctypes.memset(start, 1, size)
    return start

def break_up():
    size = (m.available() - m.LEAVE_GIB * m.GIB) // PIECE * PIECE
    start = take(size, WHOLE)
    for piece in range(start, start + size, PIECE):  # keep 4 KB, give back 60
        if not k.VirtualFree(piece + 4096, PIECE - 4096, 0x4000):
            raise ctypes.WinError(ctypes.get_last_error())
    return start, take(m.LEAVE_GIB * m.GIB, WHOLE)  # and hold the whole pieces that were left

def sign():
    times = []
    for kind in PLAIN, WHOLE:
        begin = time.perf_counter()
        start = take(m.GIB, kind)
        times.append(time.perf_counter() - begin)
        k.VirtualFree(start, 0, 0x8000)
    return times[1] / times[0]

def test(s):
    seen, signs = {}, {}

    def load(step):
        m.load(s, step)
        ms = m.passes.samples((s.folder / f"{step}.out").read_text("utf-8"))[4]
        seen[step] = statistics.quantiles(ms[-20:], n=8, method="inclusive")[0], statistics.median(ms[:20])

    m.fill_apart(m.FILL_GIB * m.GIB)
    m.passes.bench.cool_down({**m.passes.COOL, "cooldown_limit_s": 60})
    load("whole")
    signs["whole"] = sign()
    for step in "broken-1", "broken-2":
        held = break_up()  # again before each load, because Windows may have repaired something
        load(step)
        if step == "broken-2":
            signs["broken"] = sign()
        for start in held:
            k.VirtualFree(start, 0, 0x8000)
    m.fill_apart(m.FILL_GIB * m.GIB)
    load("repaired-1")
    load("repaired-2")
    signs["repaired"] = sign()
    whole, *broken = (seen[x][0] for x in ("whole", "broken-1", "broken-2"))
    verdict = ("No verdict, the start was not normal" if whole > m.NORMAL_MS else
               "Idea ended, the last passes stay normal" if max(broken) <= 1.01 * whole else
               "Open" if min(broken) < 1.03 * whole else
               "Slow, but filling does not repair it" if max(seen[x][0] for x in ("repaired-1", "repaired-2")) > m.NORMAL_MS else
               "Shown, and filling repairs it")
    s.save("Does broken RAM make passes slow?", [f"**{verdict}.** Passes of 4 tokens, in ms:", "",
           "| Load | Last 20, one in eight is faster | First 20, median |", "|---|---|---|",
           *(f"| {step} | {x:.1f} | {y:.1f} |" for step, (x, y) in seen.items()), "",
           "Sign: " + ", ".join(f"{name} {x:.2f}" for name, x in signs.items()) + "."])

if __name__ == "__main__":
    try:
        with m.passes.session("pieces") as session:
            test(session)
    except (m.passes.Ended, m.passes.bench.RunError) as e:
        raise SystemExit(str(e))
```

### Test 2: let Windows record the same two minutes

**Only after approval, because recording needs administrator rights** ([Microsoft](https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-starttracew)). It changes nothing in Windows. **Limit:** one recording. If its events are missing or look alike in whole and broken RAM, there is no second one, and only the times of Test 1 count. Its `conditions.csv` shows when each load ran. The recording also contains the names of other programs, so it must not be published. Untested. In a PowerShell window for administrators, in the project folder:

```powershell
logman create trace gpu-pages -p Microsoft-Windows-Kernel-Memory 0x400 5 -o results\patches\gpu-pages.etl -bs 1024 -nb 64 256 -max 2048 -ets
logman update trace gpu-pages -p Microsoft-Windows-DxgKrnl 0x41 5 -ets
logman stop gpu-pages -ets   # after Test 1, which runs in a normal window
Get-WinEvent -FilterHashtable @{Path='results\patches\gpu-pages.etl'; Id=12,309,7204,7205} -Oldest | ForEach-Object { $_.ToXml() } | Set-Content results\patches\gpu-pages.txt
```

- **Event 12, free pages by size:** before the loads in broken RAM, under 1 GB in medium and larger pieces, otherwise over 10 GB (80%). The unit of the larger counts is unclear, so check that the total matches the counter from section 4. **If both states look alike, Test 1 broke nothing, and its verdict does not count.**
- **Event 309, entries for the graphics unit:** add up `NumPageTableUpdateEntries` where `PageTableLevel` is 0. About 78,000 per load mean 64 KB pages, 1.24 million mean 4 KB. A second sign is an 8 in `Flags`: it marks entries that point to tables of 64 KB pages ([`Use64KBPages`](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/d3dkmddi/ns-d3dkmddi-_dxgk_updatepagetableflags)). Even if both say 4 KB, the driver may join neighbours by itself, which the recording does not show.
- **Events 7204 and 7205:** do they appear after a load, and is less enlarged in broken RAM (40%)? If they never appear, nothing is left to support the second assumption in section 5.

## 7. Named, but not worth a test

- **Other block sizes:** on graphics cards under Windows, blocks of 4 GiB helped one setup (8.9 to 40.3 tok/s), and brought another +50% in short chats and -77% in long ones. Under Linux, nothing changed ([issue 27734](https://github.com/ggml-org/llama.cpp/issues/27734)). Nothing was found for shared memory, and blocks of 1 GiB already hold 16,384 whole pieces. Chance of 2% or more: 3%.
- **`Use64KPages`:** an undocumented change to Windows that needs a restart. Worth considering only if Test 1 ends the idea and Test 2 shows entries for 4 KB in the normal state as well.
- **Real large pages for programs:** need the Windows right to lock pages, a security setting, and an engine that imports such memory. Intel's gmmlib excludes imported memory from 64 KB pages (`ExistingSysMem`).
- **Memory of kind 0:** needs a new build, and no source says that it gets larger pages.

## 8. Not found

- The page sizes that Intel's Vulkan driver uses on this chip under Windows, and the cost of a missed look-up on Xe-LPG.
- Descriptions of `OpportunisticSysMem64KBPageSupported` and `LargePageUpgrade`, a documented sign of scattered memory without administrator rights, and reports by others about loads of different speed on Intel's integrated graphics under Windows.
