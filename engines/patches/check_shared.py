r"""Is the GPU program with shared inputs right (patch 0014)? It has to pass this before anything is timed. Nothing here is a speed.

    python -B engines\patches\check_shared.py device     does the graphics driver allow it? A second, and it needs no build
    python -B engines\patches\check_shared.py            everything: about 10 minutes the first time (estimated), 20 at most
    python -B engines\patches\check_shared.py 64         the same with 4, 8, 16 or 64 threads per group instead of 32
    python -B engines\patches\check_shared.py official   a second opinion: llama.cpp's own check of single steps against the processor, where the new program
                                                         takes every matrix that it can. 70 minutes at most
    python -B engines\patches\check_shared.py states     the same check for the steps with the running state (patch 0003), which "official" leaves out. 30 minutes
                                                         at most. Needed before any run in the harness, not for E128
    python -B engines\patches\passes.py stop             ends any of them within seconds, from anywhere

--engine NAME, behind any of them, checks another folder in engines\ instead of llama.cpp-b13683-shared. Every new DLL has to pass, also if only another patch
was added. All but the first need the build with patch 0014 (engines\patches\branches\build.py), an open lid and the charger, but neither a cool nor a quiet
laptop. They hold the engine lock. The whole passes need 9 GB of free RAM.

WORDS. A step is one matrix times the inputs of some tokens. Into many of these steps, the engine merges the small steps that follow: it compiles the program
of the matrix again, with a few more lines. In the 9B, it does that for 176 of the 249 matrices (E031), so the merged programs matter most.

WHAT HAS TO BE TRUE
    The device         The driver allows a group with so many threads (maxComputeWorkgroupSubgroups), so many workers and so much shared memory.
    Without switches   Without the switches of patch 0014, the new build gives the same bits as the confirmed one (engines\llama.cpp-b13683-own), compiles the same
                       matrix programs and merges the same steps. That goes for single steps and for whole passes of the 9B, so it also covers the other patches
                       in the new build.
    Each format        Single steps with random numbers and 2 to 16 tokens agree with today's program: all sizes that the 9B and DFlux have (65,803 rows stand in for
                       the word tables), few rows, numbers of rows that 8 does not divide, other widths, and four kinds of merged steps.
    Whole passes       The real 9B reads a text in passes of 2, 4, 5, 6, 8, 9, 12 and 16 tokens, with everything that it merges. Its scores differ from those of
                       today's program no more than two of today's shapes differ from each other, where nothing but the rounding changes. The new program
                       has to take every matrix with one of its formats, at each of these sizes, and as many merged programs as today's.
And everywhere: every program compiles, no merge is skipped, and no program runs out of registers. A mistake in a merged program would not stop the engine. It
would only say "skipping fusion" and run the steps one by one.

LIMITS, fixed before the first run
    Single steps       A result may be off by 2e-5 of the largest one. Rounding makes at most 8e-7 (measured between two of today's shapes, 25 December), one wrong
                       word of weights at least 2e-3 (calculated).
    Whole passes       The usual difference of two scores may be three times as large as between today's two shapes, plus 0.01. Another best token is allowed only
                       if the scores of both are less than 0.32 apart, the project's limit for a near-tie.
    Registers          The driver must not report anything spilled. Its "Scratch Memory Size" shows that: 0 with today's best shapes, and 4 to 18 KB with 4 rows
                       per group, which E120 found to be slow. If it reports nothing at all, a large matrix has to be read with at least 16 GB/s, because
                       a program that spills is far slower. That number is a guess. Spilling costs time, but makes no result wrong.

NOT CHECKED: whole rounds with DFlux. Its format (Q4_0) and its sizes are among the single steps.

Everything is saved in results\patches\<time>-check-shared\.
"""
import collections
import ctypes as C
import importlib.util
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

CHILD, HERE = "child", Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if sys.argv[1:2] == [CHILD]:  # the parts that compute. They run in a Python with numpy and do not find the modules below
    import numpy as np
else:
    import many_tokens
    import passes
    import shared_inputs
    import small_groups
    from passes import bench, winsys

GPU, TOKENS, SIZES = "Vulkan0", 16, range(2, 17)
HALVES = slice(0, 8), slice(8, 16)  # today's programs compute 16 tokens in two halves, because without switches they are made for up to 8
KINDS = {  # format: its number in ggml.h, weights of a block, bytes of a block, where its scales of 16 bits begin, and how many it has
    "q4_K": (12, 256, 144, 0, 2), "q5_K": (13, 256, 176, 0, 2), "q6_K": (14, 256, 210, 208, 1), "q4_0": (2, 32, 18, 0, 1), "q8_0": (8, 32, 34, 0, 1)}
FORMATS = "q4_K", "q5_K", "q6_K", "q4_0"  # of the new program. Q8_0 keeps today's
TABLE = 65803  # 8 does not divide it, and from 65,536 rows on the engine numbers the groups in another way
REAL = {  # rows and columns
    "q4_K": ((1024, 4096), (4096, 4096), (8192, 4096), (12288, 4096), (4096, 12288)), "q5_K": ((4096, 4096), (8192, 4096)),
    "q6_K": ((1024, 4096), (4096, 12288), (TABLE, 4096)), "q8_0": ((32, 4096),),
    "q4_0": ((1024, 4096), (4096, 4096), (12288, 4096), (4096, 12288), (4096, 20480), (TABLE, 4096))}
FEW = tuple((rows, 256) for rows in (*range(1, 10), 31, 33))
ODD = tuple((rows, 4096) for rows in range(1025, 1032))
WIDE = (40, 512), (40, 1024), (40, 2048), (37, 4352)  # 4352 columns are 17 blocks, which no number of threads divides
FORMS = {  # what follows the matrix y. a and b are further inputs of the same size
    "": lambda g, y, a, b: y,
    "silu": lambda g, y, a, b: g.call("ggml_silu", y),
    "silu, mul": lambda g, y, a, b: g.call("ggml_mul", g.call("ggml_silu", y), g.put(b)),
    "add": lambda g, y, a, b: g.call("ggml_add", y, g.put(a)),
    "mul, add": lambda g, y, a, b: g.call("ggml_add", g.call("ggml_mul", y, g.put(b)), g.put(a))}
MERGED_SIZES = 2, 8, 9, 16
WHOLE = 2, 4, 5, 6, 8, 9, 12, 16  # tokens in a pass of the whole 9B: the sizes of shared_inputs.py. For each new one, the driver compiles for 8 to 16 s (E085)
GROUPS = "Real sizes", "1 to 33 rows", "1025 to 1031 rows", "Other widths", "Merged steps"

TOLERANCE, ROUNDING, SPARE, NEAR_TIE, MIN_GBS = 2e-5, 3, 0.01, 0.32, 16  # the limits, see above
PACE, AT_ONCE, TRIES = (12288, 4096), 8, 5  # for the speed of reading: rows and columns, equal steps in a graph, and how often. The fastest counts
SHARED = "_shared"  # part of the name of every new program
TELL = {"GGML_VK_CODEGEN_VERBOSE": "1", "GGML_VK_PIPELINE_STATS": "mul_mat_vec"}  # the engine names its merged programs, the driver describes all matrix programs
TROUBLE = "failed to compile", "creation failed", "cannot run shared inputs", "has no effect"
SPILL = re.compile("spill|fill|scratch", re.I)
LIMIT_S, MINUTES, NEEDS_MIB = 300, 20, 9000  # for a part, for everything, and the free RAM for the 9B


# ---------------------------------------------------------------- what the driver allows

def device():
    """Asks Vulkan itself, so no engine is needed. The structures and numbers are those of vulkan_core.h, version 1.4.357."""
    U, P = C.c_uint32, C.c_void_p
    head = ("kind", C.c_int), ("next", P)

    def struct(*fields):
        return type("Struct", (C.Structure,), {"_fields_": fields})
    App = struct(*head, ("name", P), ("version", U), ("engine", P), ("engine_version", U), ("api", U))
    Create = struct(*head, ("flags", U), ("app", P), ("layers", U), ("layer_names", P), ("extensions", U), ("extension_names", P))
    Limits = struct(("a", U * 11), ("b", C.c_uint64 * 2), ("c", U * 38), ("memory", U), ("d", U * 3), ("workers", U), ("size", U * 3), ("rest", U * 200))
    Properties = struct(*head, ("numbers", U * 5), ("name", C.c_char * 256), ("id", C.c_char * 16), ("limits", Limits))
    Subgroups = struct(*head, ("least", U), ("most", U), ("threads", U), ("stages", U))
    Extension = struct(("name", C.c_char * 256), ("version", U))

    app = App(0, None, None, 0, None, 0, 1 << 22 | 3 << 12)  # Vulkan 1.3
    create, instance, count = Create(1, None, 0, C.addressof(app)), P(), U()
    vk = C.WinDLL("vulkan-1.dll", winmode=0x800)  # only from the system folder
    if code := vk.vkCreateInstance(C.byref(create), None, C.byref(instance)):
        raise passes.Ended(f"Vulkan did not start, error {code}")
    try:
        vk.vkEnumeratePhysicalDevices(instance, C.byref(count), None)
        handles = (P * count.value)()
        vk.vkEnumeratePhysicalDevices(instance, C.byref(count), handles)
        for handle in map(P, handles):
            subgroups = Subgroups(1000225000)
            about = Properties(1000059001, C.addressof(subgroups))
            vk.vkGetPhysicalDeviceProperties2(handle, C.byref(about))
            if about.numbers[2] == 0x8086:  # Intel
                vk.vkEnumerateDeviceExtensionProperties(handle, None, C.byref(count), None)
                offered = (Extension * count.value)()
                vk.vkEnumerateDeviceExtensionProperties(handle, None, C.byref(count), offered)
                return {"name": about.name.decode(), "threads": subgroups.threads, "least": subgroups.least, "most": subgroups.most,
                        "workers": min(about.limits.workers, about.limits.size[0]), "memory": about.limits.memory,
                        "statistics": any(x.name == b"VK_KHR_pipeline_executable_properties" for x in offered)}
        raise passes.Ended("Vulkan offers no graphics unit from Intel")
    finally:
        vk.vkDestroyInstance(instance, None)


def refusals(d, threads):
    """Why the engine would not use the new program here, by the same rules as in the patch."""
    wanted = {"threads in a group": (threads, d["threads"]), "workers in a group": (8 * threads, d["workers"]),
              f"bytes of shared memory with {TOKENS} tokens": (8 * threads * TOKENS * 4, d["memory"])}
    return [f"it needs {need:,} {what}, and the driver allows {most:,}" for what, (need, most) in wanted.items() if need > most] \
        + ["the driver offers no threads with 8 workers"] * (not d["least"] <= 8 <= d["most"])


def about_device(d, threads):
    return [f"{d['name']}. The driver allows {d['threads']:,} threads (maxComputeWorkgroupSubgroups), {d['workers']:,} workers and {d['memory']:,} bytes of shared "
            f"memory in a group. A thread has {d['least']} to {d['most']} workers. It {'offers' if d['statistics'] else 'does not offer'} statistics about compiled "
            "programs.", "", *(f"- **{n} threads per group:** {'; '.join(refusals(d, n)) or 'allowed'}." for n in dict.fromkeys((threads, 32, 64, 128)))]


# ---------------------------------------------------------------- the parts that compute, in the Python with numpy

def say(**facts):
    print(json.dumps(facts), flush=True)


def cases(kind):
    """(group, name, rows, columns, form) of every step with this format."""
    plain = [(group, *size, "") for group, sizes in zip(GROUPS, (REAL[kind], FEW, ODD, WIDE)) for size in sizes]
    for group, rows, columns, form in plain + [(GROUPS[-1], *REAL[kind][0], form) for form in FORMS if form]:
        yield group, f"{kind} {rows}x{columns} {form}".strip(), rows, columns, form


def numbers(kind, rows, columns):
    """A random matrix, inputs, and two tables for the merged steps. They are the same in every program. The inputs lie around 0, so that results of both signs
    come out, because SiLU changes nothing about large positive ones."""
    number, weights, size, at, scales = KINDS[kind]
    rng = np.random.default_rng([number, rows, columns])
    blocks = np.frombuffer(rng.bytes(rows * columns // weights * size), np.uint8).reshape(-1, size).copy()
    blocks[:, at:at + 2 * scales] = rng.uniform(0.0005, 0.002, (len(blocks), scales)).astype(np.float16).view(np.uint8)
    return blocks, *(rng.normal(size=(TOKENS, n)).astype(np.float32) for n in (columns, rows, rows))


def compute(ggml, kind, rows, columns, form, parts):
    """One matrix with the inputs of these tokens, all in one graph. Returns the results of each part, with a line for each token."""
    blocks, x, a, b = numbers(kind, rows, columns)
    with ggml.graph(GPU) as g:
        w = g.put(blocks, KINDS[kind][0], (columns, rows))
        results = g.run(*[FORMS[form](g, g.call("ggml_mul_mat", w, g.put(x[p])), a[p], b[p]) for p in parts])
    return [y.reshape(-1, rows) for y in results]


def steps(ggml, file):
    """Every step of every format, without switches. The first time, the results are saved. After that, they have to be the same bits."""
    found = {name: np.concatenate(compute(ggml, kind, *case, HALVES)) for kind in KINDS for _, name, *case in cases(kind)}
    if file.exists():
        with np.load(file) as right:
            return say(steps=len(found), other=[name for name, y in found.items() if not np.array_equal(y, right[name])])
    np.savez(file, **found)
    say(steps=len(found))


def shared(ggml, file, kind):
    """The new program: every step of a format with 2 to 16 tokens, against the saved results. Then how fast it reads a large matrix."""
    with np.load(file) as right:
        for group, name, rows, columns, form in cases(kind):
            want, sizes = right[name], MERGED_SIZES if form else SIZES
            for n, y in zip(sizes, compute(ggml, kind, rows, columns, form, [slice(n) for n in sizes])):
                say(group=group, step=f"{name} with {n} tokens", apart=float(np.nan_to_num(abs(y - want[:n]).max(), nan=np.inf) / abs(want).max()))
    blocks, x, *_ = numbers(kind, *PACE)
    for n in SIZES:
        with ggml.graph(GPU) as g:
            w, inputs, times = g.put(blocks, KINDS[kind][0], PACE[::-1]), g.put(x[:n]), []
            g.prepare(*[g.call("ggml_mul_mat", w, inputs) for _ in range(AT_ONCE)])
            for _ in range(TRIES):
                begin = time.perf_counter()
                g.compute()
                times.append(time.perf_counter() - begin)
        say(tokens=n, gbs=AT_ONCE * blocks.nbytes / min(times) / 1e9)


def whole(folder, file):
    """The 9B reads a text in passes of 2 to 16 tokens. The first time, all its scores are saved. After that, they are compared with the saved ones."""
    sys.path.append(str(ROOT / "research"))
    import word_table_test as old  # its connection to llama.dll has proven itself in several counts
    old.ENGINE = ROOT / folder
    ggml, lib, model, context = old.library()
    ggml.ggml_backend_load_all_from_path(str(old.ENGINE).encode())
    lib.llama_backend_init()
    context.n_ctx, context.n_batch, context.n_ubatch = 1024, 512, 512
    context.n_outputs_max = context.n_outputs_max_per_seq = TOKENS
    context.n_threads = context.n_threads_batch = 6
    loaded = lib.llama_model_load_from_file(str(old.MODEL).encode(), model)
    engine = SimpleNamespace(lib=lib, vocab=lib.llama_model_get_vocab(loaded), context=lib.llama_init_from_model(loaded, context))
    text, scores = old.Engine.tokenize(engine, (old.SOURCE / "CONTRIBUTING.md").read_text("utf-8", "replace")[:3000]), {}
    for n in WHOLE * 2:
        now, text = text[:n], text[n:]
        old.Engine.decode(engine, now, [1] * n)
        scores.setdefault(str(n), []).extend(np.ctypeslib.as_array(lib.llama_get_logits_ith(engine.context, i), (old.VOCAB,)).copy() for i in range(n))
    scores = {n: np.array(rows) for n, rows in scores.items()}
    if not file.exists():
        np.savez(file, **scores)
        return
    with np.load(file) as right:
        for n, got in scores.items():
            want = right[n]
            gap = want.max(1) - np.take_along_axis(want, got.argmax(1)[:, None], 1)[:, 0]  # by how much today's program rates the other best token lower
            apart = np.sqrt(np.mean((got - want) ** 2, 1))
            say(tokens=int(n), gap=float(gap.max()), apart=float(np.nan_to_num(apart, nan=np.inf).max()))


def child(what, folder, file, *kind):
    if what == "whole":
        whole(folder, Path(file))
    else:
        sys.path.append(str(HERE / "branches"))
        from ggml_direct import LOG, Ggml
        ggml = Ggml(ROOT / folder)
        os.write(2, ggml.text().encode())
        ggml.loggers = ggml.logger, LOG(lambda level, text, data: os.write(2, text or b""))  # at once, so that nothing is lost if the engine ends itself
        ggml.lib.ggml_log_set(ggml.loggers[1], None)
        {"steps": steps, "shared": shared}[what](ggml, Path(file), *kind)
    say(done=True)
    os._exit(0)  # at once. Otherwise the engine might still want to log something when Python is gone already


# ---------------------------------------------------------------- starting them, and reading what they say

def python():
    """This Python, if it has everything. If not, the one of the OpenVINO export."""
    return sys.executable if all(map(importlib.util.find_spec, ("numpy", "scipy"))) else passes.READERS["ram-py"][0]


def part(s, step, what, folder, switches, file, *kind):
    """Runs one part. Returns what it found, what its log says about the matrix programs, and what is wrong so far."""
    print(f"{datetime.now():%H:%M:%S} {step}", flush=True)
    cmd = [python(), "-I", "-B", "engines/patches/check_shared.py", CHILD, what, folder, str(file), *kind]
    proc, files = s.start(step, cmd, {**switches, **TELL})
    out, log = s.finish(proc, files, LIMIT_S, must_pass=False)
    found, lines = [json.loads(x) for x in out.splitlines() if x.startswith("{") and x.endswith("}")], log.splitlines()
    names, merged, statistics, spills = collections.Counter(), collections.Counter(), set(), []
    name = ""
    for line in lines:
        if m := re.search(r"ggml_vulkan: pipeline stats for (\S+):", line):
            name = re.sub(r"_ep\d+$", "_ep", m[1])  # merged programs are numbered in the order in which they are made
            names[name] += 1
        elif m := re.match(r"ggml_vulkan:   (\S.*): (\S+)$", line):
            statistics.add(m[1])
            if SHARED in name and SPILL.search(m[1]) and m[2] not in ("0", "false"):
                spills.append(f"{name}: {m[1]} {m[2]}")
        elif m := re.search(r"ggml_vulkan: codegen \S+ from (\S+) in ", line):
            merged[m[1]] += 1
    bad = [s.clean(x.strip())[:500] for x in lines if any(y in x for y in TROUBLE) or "skipping fusion" in x and SHARED in x]
    bad += [f"the log does not confirm {x}" for x in passes.silent(switches, log)]
    if spills:
        bad.append(f"registers were spilled in {len(spills)} cases, for example {spills[0]}")
    if any("done" in x for x in found):  # the lines that were merged into the programs would only fill the folder
        files[1].write_text(s.clean("\n".join(x for x in lines if x.startswith("ggml_vulkan:")) + "\n"), encoding="utf-8", newline="\n")
    else:
        bad.append(f"it did not get to its end. Its last messages: {' '.join(s.clean(log[-1200:]).split()) or 'none'}")
    return SimpleNamespace(found=found, log=log, names=names, merged=merged, reports=any(map(SPILL.search, statistics)), statistics=statistics, spills=spills, bad=bad)


def new_name(kind):
    return f"mul_mat_vec_{kind.lower()}_q8_1_f32{SHARED}"


def changes(before, after):
    """The programs that only one of two parts has, or that one of them has more often."""
    return ", ".join([*(before - after), *(after - before)][:4])


# ---------------------------------------------------------------- the verdicts

def compare_builds(today, new, bits):
    """What is not the same in the new build, although none of its switches is set. bits: which results have other bits."""
    before, after = (today.names, today.merged), (new.names, new.merged)
    return new.bad + [f"{len(bits)} results have other bits, for example {x}" for x in bits[:1]] \
        + [f"other programs are {what}: {changes(a, b)}" for what, a, b in zip(("compiled", "merged"), before, after) if a != b]


def check_format(s, kind, file, threads, more, merges):
    """The new program with one format, in a part of its own, so that a mistake in one format does not hide the others. merges: how many merged programs today's
    program has here for one number of tokens. Returns a line of the table, and what is wrong."""
    switches = {"GGML_VK_MMV_MAX_COLS": str(TOKENS), "GGML_VK_MMVQ_SHARED_FROM": "2", "GGML_VK_MMVQ_SHARED_M": "1", **more}
    x, program = part(s, f"shared-{kind}", "shared", shared_inputs.FOLDER, switches, file, kind), new_name(kind)
    results, pace, bad = [y for y in x.found if "apart" in y], [y["gbs"] for y in x.found if "gbs" in y], x.bad
    wrong, wanted = [y for y in results if y["apart"] > TOLERANCE], merges * len(MERGED_SIZES)
    if f"shared inputs in use for {kind}: {threads} threads per group" not in x.log:
        bad.append(f"the log does not say that shared inputs are in use with {threads} threads")
    if wrong:
        worst = max(wrong, key=lambda y: y["apart"])
        bad.append(f"{len(wrong)} of {len(results)} results are wrong, most of all {worst['step']}, by {worst['apart']:.0e}")
    if x.names and x.names[program] < len(SIZES):
        bad.append(f"only {x.names[program]} of {len(SIZES)} programs were compiled")
    if others := [name for name in x.names if SHARED not in name]:
        bad.append(f"some steps still ran with today's programs: {', '.join(others)}")
    if not merges or x.merged[program] < wanted:
        bad.append(f"{x.merged[program]} programs with merged steps, {wanted or 'some'} expected")
    if not x.reports and min(pace, default=0) < MIN_GBS:
        bad.append(f"the driver does not say whether registers are spilled, and the slowest program reads only {min(pace, default=0):.0f} GB/s")
    errors = [max((y["apart"] for y in results if y["group"] == group), default=float("nan")) for group in GROUPS]
    return f"| {kind} | {' | '.join(f'{e:.0e}' for e in errors)} | {x.names[program] or 'not reported'} | {x.merged[program]} | " \
           f"{len(x.spills) if x.reports else 'not reported'} | {min(pace, default=float('nan')):.0f} |", bad


def check_passes(s, file, more):
    """The real 9B with all its merged steps. Returns what is wrong with the new build without its switch, and with it."""
    free, seen = winsys.memory()["available_mib"], {}
    if free < NEEDS_MIB:
        return [], [f"not checked, because only {free:,.0f} MiB of RAM are free. It needs {NEEDS_MIB:,}"]
    today, switches = many_tokens.TWO_ROWS, {**shared_inputs.SWITCHES, **more}
    for name, folder, extra in (("today", passes.PATCHED, today), ("small-groups", passes.PATCHED, small_groups.SHAPES[small_groups.MIXED]),
                                ("switched-off", shared_inputs.FOLDER, today), ("shared", shared_inputs.FOLDER, switches)):
        x = seen[name] = part(s, f"passes-{name}", "whole", folder, extra, file)
        x.rows = {y["tokens"]: y for y in x.found if "gap" in y}
        if name != "today" and (missing := set(WHOLE) - set(x.rows)):
            x.bad.append(f"no result with {', '.join(map(str, sorted(missing)))} tokens")
        if folder == passes.PATCHED and x.bad:
            raise passes.Ended(f"whole passes already fail with the confirmed build, so there is nothing to compare with: {'; '.join(x.bad)}")
    control, off, new = (seen[name] for name in ("small-groups", "switched-off", "shared"))
    limit = ROUNDING * max(y["apart"] for y in control.rows.values()) + SPARE
    other = [f"the scores of the 9B with {n} tokens, usually by {y['apart']:.4f}" for n, y in off.rows.items() if y["apart"]]
    over = [n for n, y in new.rows.items() if not (y["apart"] <= limit and y["gap"] <= NEAR_TIE)]
    if over:
        new.bad.append(f"the scores are too far from those of today's program with {', '.join(map(str, over))} tokens")
    new.bad += [f"shared inputs are not in use for {x}" for x in shared_inputs.FORMATS if f"shared inputs in use for {x}:" not in new.log]
    merged = sum(n for name, n in new.merged.items() if SHARED in name)
    for kind in shared_inputs.FORMATS:
        program, here = new_name(kind), f"_{kind.lower()}_"
        ran, needed = new.merged[program], sum(n for name, n in seen["today"].merged.items() if here in name)
        if ran != needed or not needed and kind == "q4_K":
            new.bad.append(f"{ran} programs with merged steps for {kind}, but {needed} with today's program")
        if new.names and new.names[program] != len(WHOLE):  # the driver compiles it once for each number of tokens, also if all of its steps are merged
            new.bad.append(f"the program for {kind} was compiled for {new.names[program]} of {len(WHOLE)} numbers of tokens")
        if others := {name for name in new.names + new.merged if here in name and not name.startswith(program)}:
            new.bad.append(f"some steps with {kind} still ran with other programs: {', '.join(sorted(others))}")

    def cell(x, n):
        return "{apart:.4f} | {gap:.3f}".format(**x.rows[n]) if n in x.rows else "missing | missing"
    s.save("Whole passes of the 9B", [
        "| Tokens | Usual difference of the scores, small groups | Another best token, by | Usual difference, shared inputs | Another best token, by |", "|---" * 5 + "|",
        *(f"| {n} | {cell(control, n)} | {cell(new, n)} |" for n in WHOLE), "",
        f"Two passes of each size, compared with today's program in P7's shape. Of their tokens, the one with the largest value counts. Allowed: {limit:.4f} for the usual "
        f"difference (root mean square over the whole vocabulary), and {NEAR_TIE} for another best token. 0 means that the best token is the same.", "",
        f"- **Merged programs:** {merged} with shared inputs, and {sum(new.merged.values()) - merged} with today's programs. P7's shape alone has "
        f"{sum(seen['today'].merged.values())}, small groups have {sum(control.merged.values())}."])
    return compare_builds(seen["today"], off, other), new.bad


def everything(s, threads):
    """All parts, one after the other. Returns {part: what is wrong with it}."""
    facts, more = device(), {} if threads == 32 else {"GGML_VK_MMVQ_SHARED_THREADS": str(threads)}
    bad, results, scores = {"The device": refusals(facts, threads)}, s.folder / "steps.npz", s.folder / "scores.npz"
    s.save("The engine and the device", [shared_inputs.engine(), "", *about_device(facts, threads)])
    if bad["The device"]:
        return bad  # the engine would only run today's programs
    try:
        today = part(s, "today", "steps", passes.PATCHED, {}, results)
        if today.bad:
            raise passes.Ended(f"the confirmed build already fails here, so there is nothing to compare with: {'; '.join(today.bad)}")
        new, lines = part(s, "without-switches", "steps", shared_inputs.FOLDER, {}, results), []
        bad["Without switches"] = compare_builds(today, new, next((x["other"] for x in new.found if "other" in x), []))
        for kind in FORMATS:
            merges = sum(n for name, n in today.merged.items() if f"_{kind.lower()}_" in name)
            line, bad[f"Format {kind}"] = check_format(s, kind, results, threads, more, merges)
            lines.append(line)
        heads = "Format", *GROUPS, "Programs", "Merged programs", "Spills", "Slowest reading, GB/s"
        s.save("Single steps with the new program", [
            f"| {' | '.join(heads)} |", "|---" * len(heads) + "|", *lines, "",
            f"The first five columns have the largest difference from today's program, against the largest result of the step. Allowed: {TOLERANCE:.0e}.", "",
            f"What the driver says about a program: {', '.join(sorted(today.statistics)) or 'nothing'}.",
            *(["", *(f"- **{name}:** {'. '.join(reasons)}" for name, reasons in bad.items() if reasons)] if any(bad.values()) else [])])  # in case the rest fails
        off, bad["Whole passes"] = check_passes(s, scores, more)
        bad["Without switches"] += off
    finally:
        for file in (results, scores):  # up to 150 MB
            file.unlink(missing_ok=True)
    return bad


def official(states=False):
    """The check of patches 0001 to 0003, with the new build. The steps with the running state have a command of their own, because 0014 does not touch them.
    That check counts only results, so whether the new program really computed them is read from the logs here. Returns whether everything passed."""
    build, parts = shared_inputs.engine(), ("states",) if states else ("sizes", "matrices", "merged")
    passes.PATCHED, passes.CHECKED = shared_inputs.FOLDER, {name: passes.CHECKED[name] for name in parts}
    passes.check(passes.STATE if states else {**{k: v for k, v in shared_inputs.SWITCHES.items() if k not in passes.STATE}, "GGML_VK_MMVQ_SHARED_M": "1"})
    folder, bad = max(passes.RESULTS.glob("*-check")), []
    for name in () if states else parts:
        log = (folder / f"{name}-with.log").read_text(encoding="utf-8")
        bad += [f"{name}: the new program was not used for {kind}" for kind in FORMATS if f"shared inputs in use for {kind}: 32 threads" not in log]
        bad += [f"{name}: {x.strip()[:300]}" for x in log.splitlines() if any(y in x for y in TROUBLE) or "skipping fusion" in x and SHARED in x]
    passed = "**Passed:**" in (folder / "summary.md").read_text(encoding="utf-8") and not bad
    lines = [build, "", *(f"- {x}" for x in bad), f"**{'Passed' if passed else 'NOT PASSED'}**, also by what the logs say about the programs."]  # not in summary.md
    (folder / "engine.md").write_text("\n".join([*lines, ""]), encoding="utf-8", newline="\n")
    print(*lines, sep="\n")
    return passed


def main():
    """Returns False if something has not passed."""
    what = " ".join(shared_inputs.take_engine(sys.argv[1:])) or "32"
    if what == "device":
        facts = device()
        print("\n".join(about_device(facts, 32)))
        return not refusals(facts, 32)
    if what in ("official", "states"):
        return official(what == "states")
    if what not in ("4", "8", "16", "32", "64"):
        raise SystemExit(__doc__)
    with passes.session("check-shared", MINUTES) as s:
        bad = everything(s, int(what))
        failed = [name for name, reasons in bad.items() if reasons]
        s.save("Verdict", [*(f"- **{name}: {'NOT PASSED' if reasons else 'passed'}.** {'. '.join(reasons)}" for name, reasons in bad.items()), "",
                           f"**NOT PASSED: {', '.join(failed)}.** Nothing may be timed with {shared_inputs.FOLDER} and {what} threads per group." if failed else
                           shared_inputs.PASSED.format(shared_inputs.FOLDER, what)])
    return not failed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == [CHILD]:
        child(*sys.argv[2:])
    else:
        try:
            raise SystemExit(main() is False)
        except (passes.Ended, bench.RunError) as e:
            raise SystemExit(str(e))
