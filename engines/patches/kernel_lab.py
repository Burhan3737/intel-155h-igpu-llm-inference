r"""Can the graphics unit handle 16 tokens in the time of 8? Tries programs for it without building the engine. A diagnosis, never a published speed.

    python -B engines\patches\kernel_lab.py check    do all programs compile, and do they agree with numpy? About a minute, nothing is timed
    python -B engines\patches\kernel_lab.py          the test, all programs in one go: one to two minutes, plus cooling and the check of the memory
    python -B engines\patches\passes.py stop         ends both within seconds, from anywhere

THE IDEA. In the engine's programs, every worker fetches the inputs of all tokens for itself, and again for every 2 rows. That is one reason why each
token above 8 costs 4.3 to 10.6 ms per pass on the cool laptop (E104, E120). With SHARED INPUTS, the 8 workers of a thread calculate 8 rows at the same
place. So they need the same inputs, and fetching them once is enough for 8 rows. By calculation, 16 tokens then take hardly longer than 8
(research\vulkan-small-batches.md, "What could make a token above 8 cheaper").

THE LAB. The graphics driver also offers OpenCL, which compiles programs while it runs, by and large with the same compiler as for Vulkan. So the lab
holds the engine's programs again, written in OpenCL C, as controls, and the new ones beside them. Each one multiplies the same six matrices. They are as
large as those in a layer of the 9B and have the same format (Q4_K), but they are filled with random numbers: two with 12,288 rows, one with 12,288
columns, one with 8,192 rows and two with 4,096. The programs walk through 453 MB, so every step reads from the RAM and not from the cache of 4 MB. The
times are those of the graphics unit itself. From round to round, the order of the programs turns around. Before that, every program has to agree with
numpy on two small matrices, and must not write outside the results. One of these has 37 rows, which fill no group size evenly.

ROWS AT ONCE. Beside the times stands from how many rows a program reads at the same time, if all 1,024 threads of the graphics unit are busy
(calculated). On the hot laptop, a program that reads from fewer rows may get more out of the RAM (E109). The lab itself is too short to heat the laptop.

A WHOLE PASS, calculated: the time of the six steps, times 34.7 (the 9B has 4,263 MB of matrices without the word table, these six have 122.7), plus
35.2 ms for the word table and the small steps, plus 0.5 ms for each token above 8. The last two numbers were fitted to the passes of E104, E107 and E120.

THE GATE, fixed before the first run. The lab only counts if the controls behave as they do in the engine. There, without the 35.2 ms:
    8 tokens take 6% longer in small groups (1 thread) than in large ones (4 threads).    Needed here: at least 2%
    16 tokens take 26% longer in large groups than in small ones.                          Needed here: at least 10%
    16 tokens take 71% longer with 4 rows per group than with 2, both in small groups.     Needed here: at least 30%
All three by the medians of the rounds, and in the same direction in at least 6 of 8 rounds. If one is missed, the lab says nothing about shared inputs.
If the whole pass of a control with 2 rows is more than 10% away from the engine's, only comparisons within the lab count, not its times.

LIMITS FOR THE SHARED INPUTS, also fixed before the first run:
    16 tokens    passed, if the best of these programs needs at least 10% less time for the six steps than the best control, and less in every round
    8 tokens     they could replace the large groups there too, if the best one takes at most 3% longer than the best control
    which one    a patch takes the way that is faster with 16 tokens. Within 3%, that is the broadcast: there, the language itself guarantees that all
                 workers get the same word. With the same address, the compiler has to notice it, and for Vulkan another part of it does that. Of the
                 numbers of threads that are within 3% of the best one, it takes the one that reads from the fewest rows at once

EXPECTED: the numbers beside the programs below, written down on 25 December 2026, after 12:45 (UTC-5) and before the first run. For the controls, they are
the engine's own times. For the others, they come from the formula (R^7 + L^7)^(1/7) in the page named above. R is the time for reading the RAM: 147 ms if
2,048 rows are read at the same time, 137 with 1,024, 132 with 512, 130 with 256 (this last one is a guess). L is the work: 27 ms, plus 4.7 ms for each
token. All of it holds only if everything fits into the 128 registers of a thread. If not, a program may take twice as long.

WHAT DIFFERS FROM THE ENGINE: there, small steps are merged into these programs, some matrices have the formats Q5_K and Q6_K, and several steps may run
at the same time. The driver's store of compiled programs is switched off for the lab. So nothing is written outside the project, and the compiler gives
its messages every time.

Everything is saved in results\patches\<time>-kernel-lab...\, for refused or wrong programs also their source. If the compiler refuses a program, its messages
stand below the first table (error -11). The other numbers of errors are explained in CL/cl.h.

SOURCES, looked up on 25 December 2026:
    registry.khronos.org/OpenCL/sdk/3.0/docs/man/html/: abs.html (dot_4x8packed_ss_int), sub_group_broadcast.html, clGetKernelWorkGroupInfo.html
    registry.khronos.org/OpenCL/extensions/intel/: cl_intel_subgroups.html (block reads), cl_intel_required_subgroup_size.html (8 workers per thread, spills)
    github.com/KhronosGroup/OpenCL-Headers: CL/cl.h (numbers and functions)
    github.com/intel/intel-graphics-compiler: WIAnalysis.cpp (a broadcast from a fixed worker counts as the same for all), MemOpt.cpp and
        ConstantCoalescing.cpp (how reads are merged), zeinfo.md (what a compiled program says about itself)
    github.com/intel/compute-runtime: programmers-guide/COMPILER_CACHE.md
    Intel's optimization guide for GPUs, 2023-2: registerization-and-avoiding-register-spills.html
    chipsandcheese.com/p/intels-ambitious-meteor-lake-igpu: as soon as a program uses shared memory, the first cache shrinks from 160 to 64 KB
    llama.cpp b13683, ggml/src/ggml-vulkan/vulkan-shaders/: mul_mat_vecq.comp, mul_mat_vecq_funcs.glsl, mul_mat_vec_base.glsl, types.glsl
"""
import contextlib
import ctypes as C
import json
import re
import statistics
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor

CHILD = "child"
if sys.argv[1:2] != [CHILD]:  # the part that runs in the Python with numpy neither finds these two nor needs them
    import many_tokens
    import passes

# Every program: its name, how source() makes it, and what a whole pass takes with it, in ms, for each number of tokens.
SMALL, LARGE, FOUR = "2 rows, small groups", "2 rows, large groups", "4 rows, small groups"
CONTROLS = {SMALL: ({"rows": 2}, {8: 183, 16: 214}), LARGE: ({"rows": 2, "threads": 4}, {8: 174, 16: 259}), FOUR: ({"rows": 4}, {16: 338})}
WAYS = "broadcast", "address"
SHARED = {f"shared inputs, {way}, {threads} threads": ({"way": way, "threads": threads, "turn": turn}, ms) for threads, turn, ms in (
    (4, 256, {8: 182, 16: 188}), (8, 256, {8: 172, 16: 179}), (16, 256, {8: 167, 16: 174}), (32, 128, {8: 165, 16: 172})) for way in WAYS}
MORE = {  # No limits were fixed for these. The first two ask why large groups are slow with 16 tokens: is it the room in shared memory, or the first cache?
    "2 rows, large groups, 4 places instead of 32": ({"rows": 2, "threads": 4, "places": 4}, {16: "259, or about 200 if the room is the reason"}),
    "2 rows, small groups, shared memory without need": ({"rows": 2, "spare": True}, {16: "about 260 if the cache is the reason, or 214"}),
    "2 rows, small groups, 32 weights at a time": ({"rows": 2, "step": 32}, {8: "177", 16: "192"}),
    "shared inputs, broadcast, 1 thread": ({"way": "broadcast", "threads": 1}, {16: "208, because 8,192 rows are read at the same time"}),
    "shared inputs, broadcast, 8 threads, 128 weights at a time": ({"way": "broadcast", "threads": 8, "together": 128}, {16: "178"}),
    "shared inputs, address, 8 threads, 128 weights at a time": ({"way": "address", "threads": 8, "together": 128}, {16: "178"}),
    "shared inputs, block reads, 8 threads": ({"way": "block", "threads": 8}, {16: "179. Vulkan has no such reads"})}
ALL = {**CONTROLS, **SHARED, **MORE}

GATE = [(8, SMALL, LARGE, 2, 6), (16, LARGE, SMALL, 10, 26), (16, FOUR, SMALL, 30, 71)]  # tokens, slower, faster, needed %, in the engine
SAME_DIRECTION = 6   # rounds
SCALE_PCT = 10       # from here on, the times of whole passes do not count
SAVES_PCT = 10       # limits for the shared inputs, see above
LONGER_PCT = 3
SAME_PCT = 3

LAYER = ((12288, 4096), (12288, 4096), (4096, 12288), (8192, 4096), (4096, 4096), (4096, 4096))  # rows, columns
LAYER_MB = sum(rows * columns for rows, columns in LAYER) / 256 * 144 / 1e6  # a block of 256 weights has 144 bytes
MATRICES_MB, OTHER_MS, TOKEN_MS = 4263, 35.2, 0.5
THREADS = 1024            # of the graphics unit, with 8 workers each
COPIES = 16               # of the largest matrix, 28.3 MB each, one after the other in memory
ROUNDS, LAYERS = 8, 12    # in every round, each program goes through so many layers. The median of each step counts
CHECKS = ((40, 4096), (37, 4352))  # rows and columns for the comparison with numpy. 4352 columns are 17 blocks, which no number of threads divides
FIRST = 5                 # block with which the checked matrix begins
TOLERANCE = 1e-4          # of the largest result
MARK = -12345.0           # stands everywhere in the results before a check
BUILDERS = 4              # programs that are compiled at the same time
REST_S = 8                # after compiling, which warms the chip
MINUTES, LIMIT_S = 20, 240  # for everything together, with cooling, and for the lab itself
OPTIONS = b"-cl-std=CL3.0 -cl-mad-enable"
NEEDED = "cl_khr_integer_dot_product", "cl_khr_fp16", "cl_khr_subgroups", "cl_intel_subgroups", "cl_intel_required_subgroup_size"


# ---------------------------------------------------------------- the programs, in OpenCL C

# A block of weights and a piece of inputs both have 36 words of 32 bits:
#   256 weights:  0 scale and minimum of the block, 1 to 3 the scales and minimums of its 8 parts, 4 to 35 the weights, 4 bits each
#   128 inputs:   0 to 3 scale and sum of each 32 inputs, 4 to 35 the inputs, 8 bits each
HEAD = "".join(f"#ifdef {x}\n#pragma OPENCL EXTENSION {x} : enable\n#endif\n" for x in NEEDED) + """
#define INLINE static __attribute__((always_inline))
#define NIBBLES 0x0F0F0F0Fu
#define WORDS(p, i) (uint4)((p)[i], (p)[(i) + 1], (p)[(i) + 2], (p)[(i) + 3])  // the only way in which weights are read
#ifdef __opencl_c_integer_dot_product_input_4x8bit_packed
#define DOT(a, b) dot_4x8packed_ss_int(a, b)
#else
#define DOT(a, b) dot(as_char4(a), as_char4(b))
#endif

// two floats of 16 bits, the first one in the lower half
INLINE float2 two(const uint x) { return convert_float2(as_half2(x)); }

// scale and minimum of part i, from the first four words of a block
INLINE float2 scale(const uint4 head, const uint i)
{
    const uint by = i % 4 * 8, high = i < 4 ? by : by + 2;
    const uint s = ((i < 4 ? head.y : head.w) >> by & 15) | (head.y >> high & 48);
    const uint m = ((i < 4 ? head.z : head.w) >> (i < 4 ? by : by + 4) & 15) | (head.z >> high & 48);
    return two(head.x) * convert_float2((uint2)(s, m));
}
"""


def four(name, c):
    """Word c of words that were read four at a time."""
    return f"{name}_{c // 4}.{'xyzw'[c % 4]}"


def today(tokens, rows, threads=1, step=16, places=32, spare=False):
    """The engine's program, written out for this number of tokens and rows, with the same loop. A group adds up the parts of its workers with a subgroup
    operation, and a large one then those of its threads in shared memory. step: weights that a worker takes from each row at a time. places: room in shared
    memory for each sum, of which only one per thread is used. spare: shared memory that a small group would not need."""
    workers, stride, sums = 8 * threads, 8 * threads * step, [(j, n) for j in range(tokens) for n in range(rows)]
    turn = ["{", "const uint at = col / 32;"]
    for n in range(rows):  # the weights of all rows, once for all tokens
        turn += [f"const uint b{n} = start{n} + at, k{n} = b{n} % 8 * 8 + first, shift{n} = k{n} % 16 / 8 * 4;",
                 f"global const uint *w{n} = weights + b{n} / 8 * 36, *p{n} = w{n} + 4 + k{n} / 16 * 8 + k{n} % 8;",
                 *(f"const uint4 a{n}_{c} = WORDS(p{n}, {4 * c}) >> shift{n} & NIBBLES;" for c in range(step // 16)),
                 f"const float2 m{n} = scale(WORDS(w{n}, 0), k{n} / 8);"]
    for j in range(tokens):
        turn += ["{", f"const uint x = {j} * pieces * 4 + at;",
                 "global const uint *y = inputs + x / 4 * 36, *z = y + 4 + x % 4 * 8 + first;",
                 "const float2 ds = two(y[x % 4]);",
                 "const uint " + ", ".join(f"q{c} = z[{c}]" for c in range(step // 4)) + ";"]
        for n in range(rows):
            name = f"a{n}"
            dots = " + ".join(f"DOT({four(name, c)}, q{c})" for c in range(step // 4))
            turn.append(f"s{j}_{n} += ds.x * m{n}.x * convert_float({dots}) - m{n}.y * {'(ds.y / 2)' if step == 16 else 'ds.y'};")
        turn.append("}")
    turn += [f"col += {stride};", "}"]

    body = ["local float spare[256];"] if spare else []
    if threads > 1:
        body.append(f"local float sums[{tokens}][{rows}][{places}];")
    body += [f"const uint tid = get_local_id(0), blocks = ncols / 256, pieces = ncols / 128, first = tid % {32 // step} * 4;",
             f"const uint first_row = get_group_id(0) * {rows};",
             *(f"const uint start{n} = (first_block + min(first_row + {n}, nrows - 1) * blocks) * 8;" for n in range(rows)),
             "float " + ", ".join(f"s{j}_{n} = 0" for j, n in sums) + ";",
             f"uint col = tid * {step}, turns = ncols / {stride};",
             f"if (turns * {stride} + {step} * tid < ncols) ++turns;",
             "while (turns >= 4) {", *(turn * 4), "turns -= 4;", "}",
             "if (turns >= 2) {", *(turn * 2), "turns -= 2;", "}",
             "if (turns > 0)", *turn]
    if spare:  # every worker hands its first part on to the next one, which leaves the sum as it is
        body += ["spare[tid] = s0_0;", "barrier(CLK_LOCAL_MEM_FENCE);", "s0_0 = spare[(tid + 1) % 8];"]
    body += [f"s{j}_{n} = sub_group_reduce_add(s{j}_{n});" for j, n in sums]
    if threads > 1:
        body += ["if (get_sub_group_local_id() == 0) {", *(f"sums[{j}][{n}][get_sub_group_id()] = s{j}_{n};" for j, n in sums), "}",
                 "barrier(CLK_LOCAL_MEM_FENCE);"]
    for e in range(0, len(sums), workers):  # every worker stores other results
        body += ["{", f"const uint e = {e} + tid, j = e / {rows}, n = e % {rows};"]
        if threads > 1:
            body += [f"if (e < {len(sums)} && first_row + n < nrows) {{", "local const float *part = sums[j][n];",
                     f"results[j * nrows + first_row + n] = {' + '.join(f'part[{t}]' for t in range(threads))};", "}"]
        else:
            body += ["float value = 0;", *(f"if (e == {k}) value = s{j}_{n};" for k, (j, n) in enumerate(sums)),
                     "if (first_row + n < nrows) results[j * nrows + first_row + n] = value;"]
        body.append("}")
    return body


def same_words(way, pointer, count):
    """So many input words from this address on, as q0, q1 and so on, the same for all 8 workers of a thread."""
    own = count // 8
    if way == "address":  # everybody reads the same address
        return [f"global const uint *z = {pointer};", "const uint " + ", ".join(f"q{c} = z[{c}]" for c in range(count)) + ";"]
    if way == "block":  # one read for the whole thread. Worker k gets word 8c + k as its element c
        return [f"const uint{own} y = intel_sub_group_block_read{own}({pointer});",
                "const uint " + ", ".join(f"q{8 * c + k} = sub_group_broadcast(y.s{c}, {k})" for c in range(own) for k in range(8)) + ";"]
    return [f"global const uint *z = {pointer} + lane * {own};",  # everybody reads a part of them and hands it to the others
            "const uint " + ", ".join(f"y{c} = z[{c}]" for c in range(own)) + ";",
            "const uint " + ", ".join(f"q{own * k + c} = sub_group_broadcast(y{c}, {k})" for k in range(8) for c in range(own)) + ";"]


def shared_inputs(tokens, way, threads, turn=256, together=64):
    """The new program. Every worker calculates a row of its own, so a group has 8 rows. Its threads take turns with the weights of these rows and add up
    their parts in shared memory. way: how the 8 workers of a thread get the same input word. turn: weights of a row that a thread takes at a time, a block
    of 256 or half of it. together: how many of them are unpacked at the same time."""
    halves, groups = turn // 128, together // 64  # of 128 weights, which belong to a piece of inputs, and of 64 weights, which share 8 words
    body = [f"local float sums[{8 * threads * tokens}];"] if threads > 1 else []
    body += ["const uint lane = get_sub_group_local_id();",
             "const uint thread = sub_group_broadcast(get_sub_group_id(), 0);  // so that the compiler sees that it is the same for all 8",
             "const uint blocks = ncols / 256, pieces = ncols / 128, first_row = get_group_id(0) * 8;",
             "const uint start = first_block + min(first_row + lane, nrows - 1) * blocks;",
             "float " + ", ".join(f"s{j} = 0" for j in range(tokens)) + ";",
             f"for (uint piece = thread * {halves}; piece < pieces; piece += {threads * halves}) {{",
             "global const uint *w = weights + (start + piece / 2) * 36;",
             "const uint4 head = WORDS(w, 0);"]
    for half in range(halves):  # 128 weights, and a piece of inputs for each token
        body += ["{", f"const uint side = {half if halves == 2 else 'piece % 2'};", "global const uint *v = w + side * 16;"]
        for j in range(tokens):
            body += [f"global const uint *x{j} = inputs + ({j} * pieces + piece + {half}) * 36;", f"const float2 e{j} = two(x{j}[lane % 4]);",
                     *(f"const float2 u{j}_{i} = (float2)(sub_group_broadcast(e{j}.x, {i}), sub_group_broadcast(e{j}.y, {i}));" for i in range(4))]
        for g0 in range(0, 2, groups):
            body.append("{")
            for g in range(g0, g0 + groups):
                for c in range(2):
                    body.append(f"const uint4 r{g}_{c} = WORDS(v, {4 + 8 * g + 4 * c}), l{g}_{c} = r{g}_{c} & NIBBLES, h{g}_{c} = r{g}_{c} >> 4 & NIBBLES;")
                body += [f"const float2 m{i} = scale(head, side * 4 + {i});" for i in (2 * g, 2 * g + 1)]
            for j in range(tokens):
                body += ["{", *same_words(way, f"x{j} + {4 + 16 * g0}", 16 * groups)]
                for i in range(2 * g0, 2 * (g0 + groups)):  # 32 weights with the same scale: the low or the high halves of 8 words
                    name = f"{'lh'[i % 2]}{i // 2}"
                    dots = " + ".join(f"DOT({four(name, c)}, q{8 * (i - 2 * g0) + c})" for c in range(8))
                    body.append(f"s{j} += u{j}_{i}.x * (m{i}.x * convert_float({dots})) - m{i}.y * u{j}_{i}.y;")
                body.append("}")
            body.append("}")
        body.append("}")
    body.append("}")

    if threads == 1:
        return [*body, "if (first_row + lane < nrows) {", *(f"results[{j} * nrows + first_row + lane] = s{j};" for j in range(tokens)), "}"]
    each, apart = -(-tokens // threads), 8 * tokens  # tokens whose results a thread stores. Places between the parts of two threads
    body += [f"local float *mine = sums + (thread * 8 + lane) * {tokens};", *(f"mine[{j}] = s{j};" for j in range(tokens)),
             "barrier(CLK_LOCAL_MEM_FENCE);", f"local const float *part = sums + lane * {tokens} + thread * {each};"]
    for i in range(each):
        total = " + ".join(f"part[{t * apart + i}]" for t in range(threads))
        body += [f"if (thread * {each} + {i} < {tokens} && first_row + lane < nrows)",
                 f"results[(thread * {each} + {i}) * nrows + first_row + lane] = {total};"]
    return body


def shape(name):
    """How many workers and rows a group has."""
    how = ALL[name][0]
    return 8 * how.get("threads", 1), how.get("rows", 8)


def rows_at_once(name):
    workers, rows = shape(name)
    return 8 * THREADS // workers * rows


def source(name, tokens):
    how = ALL[name][0]
    return "\n".join([
        HEAD, f"__attribute__((intel_reqd_sub_group_size(8))) __attribute__((reqd_work_group_size({shape(name)[0]}, 1, 1)))",
        "kernel void matrix_step(global const uint *restrict weights, global const uint *restrict inputs, global float *restrict results,",
        "                        const uint first_block, const uint nrows, const uint ncols)",
        "{", *(shared_inputs if "way" in how else today)(tokens, **how), "}", ""])


def programs():
    return [(name, tokens) for name, (_, ms) in ALL.items() for tokens in ms]


# ---------------------------------------------------------------- the graphics unit, in the Python with numpy

P, U, I, L, S = C.c_void_p, C.c_uint32, C.c_int32, C.c_uint64, C.c_size_t
ASK = I, P, U, S, P, P  # the questions about an object: which question, how much room there is for the answer, where, and how long the answer is
COPY = I, P, P, U, S, S, P, U, P, P
CALLS = {  # result and arguments
    "clGetPlatformIDs": (I, U, P, P), "clGetPlatformInfo": ASK, "clGetDeviceIDs": (I, P, L, U, P, P), "clGetDeviceInfo": ASK,
    "clCreateContext": (P, P, U, P, P, P, P), "clCreateCommandQueueWithProperties": (P, P, P, P, P), "clCreateBuffer": (P, P, L, S, P, P),
    "clCreateProgramWithSource": (P, P, U, P, P, P), "clBuildProgram": (I, P, U, P, C.c_char_p, P, P), "clGetProgramInfo": ASK,
    "clGetProgramBuildInfo": (I, P, P, U, S, P, P), "clCreateKernel": (P, P, C.c_char_p, P), "clGetKernelWorkGroupInfo": (I, P, P, U, S, P, P),
    "clSetKernelArg": (I, P, U, S, P), "clEnqueueNDRangeKernel": (I, P, P, U, P, P, P, U, P, P), "clEnqueueWriteBuffer": COPY,
    "clEnqueueReadBuffer": COPY, "clFinish": (I, P), "clGetEventProfilingInfo": ASK, "clReleaseEvent": (I, P)}


def text(raw):
    return raw.split(b"\0")[0].decode("utf-8", "replace").strip()


def number(raw):
    return int.from_bytes(raw, "little")


def sections(elf):
    """{name: content} of a compiled program, which the driver keeps as an ELF file of 64 bits."""
    if elf[:4] != b"\x7fELF":
        return {}
    (at,), (size, count, names) = struct.unpack_from("<Q", elf, 0x28), struct.unpack_from("<3H", elf, 0x3A)
    heads = [struct.unpack_from("<2I4Q", elf, at + i * size) for i in range(count)]  # name, type, flags, address, place, length
    return {text(elf[heads[names][4] + name:][:200]): elf[place:place + length] for name, _, _, _, place, length in heads}


class Gpu:
    """The graphics unit through OpenCL. OpenCL.dll is the one of Windows, which passes every call on to the driver."""

    def __init__(self):
        self.cl = C.WinDLL("OpenCL.dll", winmode=0x800)  # only from the system folder
        for name, (result, *arguments) in CALLS.items():
            call = getattr(self.cl, name)
            call.restype, call.argtypes = result, arguments
        self.device = self.find()
        self.devices = (P * 1)(self.device)
        self.context = self.make("clCreateContext", None, 1, self.devices, None, None)
        self.queue = self.make("clCreateCommandQueueWithProperties", self.context, self.device, (L * 3)(0x1093, 2, 0))  # one that keeps times

    def do(self, name, *args):
        code = getattr(self.cl, name)(*args)
        if code:
            raise RuntimeError(f"{name}: OpenCL error {code}")

    def make(self, name, *args):
        """For the functions that return an object, and an error in their last argument."""
        error = I()
        made = getattr(self.cl, name)(*args, C.byref(error))
        if error.value:
            raise RuntimeError(f"{name}: OpenCL error {error.value}")
        return made

    def ask(self, name, *args):
        size = S()
        self.do(name, *args, 0, None, C.byref(size))
        answer = C.create_string_buffer(size.value)
        self.do(name, *args, size.value, answer, None)
        return answer.raw

    def find(self):
        """Intel's own driver. Windows may offer the same chip a second time, through Microsoft's translation to Direct3D."""
        count = U()
        self.do("clGetPlatformIDs", 0, None, C.byref(count))
        platforms, device = (P * count.value)(), P()
        self.do("clGetPlatformIDs", count.value, platforms, None)
        for platform in platforms:
            if b"Intel" in self.ask("clGetPlatformInfo", platform, 0x0903) and self.cl.clGetDeviceIDs(platform, 4, 1, C.byref(device), None) == 0:
                return device.value
        raise RuntimeError("Intel's OpenCL driver for the graphics unit was not found")

    def about(self):
        name, driver, units, shared, offered = (self.ask("clGetDeviceInfo", self.device, x) for x in (0x102B, 0x102D, 0x1002, 0x1023, 0x1030))
        return {"device": text(name), "driver": text(driver), "units": number(units), "shared_kb": number(shared) // 1024,
                "missing": [x for x in NEEDED if x not in text(offered).split()]}

    def build(self, code):
        """Compiles a program. Returns what is known about it, and the program ready to run, or None if the compiler refused it."""
        program = self.make("clCreateProgramWithSource", self.context, 1, (C.c_char_p * 1)(code.encode()), None)
        begin = time.perf_counter()
        error = self.cl.clBuildProgram(program, 1, self.devices, OPTIONS, None, None)
        known = {"build_s": round(time.perf_counter() - begin, 1), "log": text(self.ask("clGetProgramBuildInfo", program, self.device, 0x1183))[:3000]}
        if error:
            return {**known, "failed": error}, None
        kernel = self.make("clCreateKernel", program, b"matrix_step")
        for key, question in (("spill", 0x4109), ("private", 0x11B4), ("shared", 0x11B2)):
            with contextlib.suppress(RuntimeError):  # not every driver answers
                known[key] = number(self.ask("clGetKernelWorkGroupInfo", kernel, self.device, question))
        with contextlib.suppress(RuntimeError, struct.error, IndexError, KeyError):
            content = C.create_string_buffer(number(self.ask("clGetProgramInfo", program, 0x1165)))
            self.do("clGetProgramInfo", program, 0x1166, 8, (P * 1)(C.addressof(content)), None)
            parts = sections(content.raw)
            known["code_kb"] = round(len(parts[".text.matrix_step"]) / 1024, 1)
            known.update(re.findall(r"^\s*(grf_count|simd_size|spill_size|private_size|slm_size):\s*(\d+)", text(parts[".ze_info"]), re.M))
        return known, kernel

    def copy(self, name, buffer, array, at=0):
        """Writes a numpy array into a buffer or reads it from there, and waits until that is done."""
        self.do(name, self.queue, buffer, 1, at, array.nbytes, array.ctypes.data, 0, None, None)

    def step(self, name, kernel, buffers, first_block, nrows, ncols):
        """Puts one matrix step into the queue."""
        for i, value in enumerate([*map(P, buffers), U(first_block), U(nrows), U(ncols)]):
            self.do("clSetKernelArg", kernel, i, C.sizeof(value), C.byref(value))
        (workers, rows), event = shape(name), P()
        self.do("clEnqueueNDRangeKernel", self.queue, kernel, 1, None, (S * 1)(-(-nrows // rows) * workers), (S * 1)(workers), 0, None, C.byref(event))
        return event

    def ms(self, event):
        """How long a finished step took on the graphics unit."""
        times = L(), L()
        for value, question in zip(times, (0x1282, 0x1283)):  # start and end
            self.do("clGetEventProfilingInfo", event, question, 8, C.byref(value), None)
        self.do("clReleaseEvent", event)
        return (times[1].value - times[0].value) / 1e6


def random_blocks(np, rng, count, pairs, low, high):
    """Blocks of 36 words with so many pairs of 16-bit floats in front. All other bits are random, and any bits are valid there. low and high hold for
    both numbers of a pair, or have one value for each."""
    blocks = rng.integers(0, 2**32, (count, 36), dtype=np.uint32)
    blocks[:, :pairs] = rng.uniform(low, high, (count, pairs, 2)).astype(np.float16).view(np.uint32)[..., 0]
    return blocks


def reference(np, weights, inputs, nrows, ncols, tokens=16):
    """What a step should give, in 64 bits, by the definition of the format in ggml-quants.c (dequantize_row_q4_K). One line per token."""
    w = weights[:nrows * ncols // 256].reshape(nrows, -1, 36)
    base = w[..., :1].copy().view(np.float16).astype(np.float64)
    a, b, c = np.split(w[..., 1:4].copy().view(np.uint8), 3, axis=-1)  # 4 bytes each
    scales = np.concatenate([a & 63, (c & 15) | ((a >> 6) << 4)], axis=-1) * base[..., :1]
    minimums = np.concatenate([b & 63, (c >> 4) | ((b >> 6) << 4)], axis=-1) * base[..., 1:]
    q = w[..., 4:].copy().view(np.uint8).reshape(nrows, -1, 4, 1, 32)
    q = np.concatenate([q & 15, q >> 4], axis=3).reshape(nrows, -1, 32).astype(np.float64)
    x = inputs[:tokens * ncols // 128].reshape(tokens, -1, 36)
    ds = x[..., :4].copy().view(np.float16).astype(np.float64).reshape(tokens, -1, 2)
    products = np.einsum("rpi,tpi->trp", q, x[..., 4:].copy().view(np.int8).reshape(tokens, -1, 32).astype(np.float64))  # row, part, input, token
    scales, minimums = scales.reshape(nrows, -1), minimums.reshape(nrows, -1)
    return np.einsum("trp,rp,tp->tr", products, scales, ds[..., 0]) - np.einsum("rp,tp->tr", minimums, ds[..., 1])


def say(**facts):
    print(json.dumps(facts), flush=True)


def child(mode):
    """Prints one line of JSON for everything that it finds out."""
    import numpy as np
    gpu, rng = Gpu(), np.random.default_rng(1)
    say(**gpu.about())
    weights = random_blocks(np, rng, LAYER[0][0] * LAYER[0][1] // 256, 1, 0.0005, 0.002)
    # With sums as large as these, both parts of a result have about the same size. So the comparison with numpy also finds a wrong minimum.
    inputs = random_blocks(np, rng, 16 * max(columns for _, columns in LAYER) // 128, 4, (0.01, 10), (1, 300))
    marks = np.full(16 * max(rows for rows, _ in LAYER) + 1000, MARK, np.float32)
    buffers = [gpu.make("clCreateBuffer", gpu.context, 1, size, None) for size in (COPIES * weights.nbytes, inputs.nbytes, marks.nbytes)]
    for i in range(COPIES):
        gpu.copy("clEnqueueWriteBuffer", buffers[0], weights, i * weights.nbytes)
    gpu.copy("clEnqueueWriteBuffer", buffers[1], inputs)

    todo, ready, right = programs(), [], {size: reference(np, weights[FIRST:], inputs, *size) for size in CHECKS}
    with ThreadPoolExecutor(BUILDERS) as pool:
        for (name, tokens), (known, kernel) in zip(todo, pool.map(lambda x: gpu.build(source(*x)), todo)):
            say(program=name, tokens=tokens, **known)
            if kernel:
                ready.append((name, tokens, kernel))
    good = []
    for name, tokens, kernel in ready:
        errors, outside = [], False
        for (nrows, ncols), values in right.items():
            got, count = marks.copy(), tokens * nrows
            gpu.copy("clEnqueueWriteBuffer", buffers[2], marks)
            event = gpu.step(name, kernel, buffers, FIRST, nrows, ncols)
            gpu.copy("clEnqueueReadBuffer", buffers[2], got)  # waits for the step
            gpu.ms(event)
            errors.append(float(abs(got[:count].reshape(tokens, nrows) - values[:tokens]).max() / abs(values).max()))
            outside |= bool((got[count:] != MARK).any())
        fine = all(x <= TOLERANCE for x in errors) and not outside
        say(program=name, tokens=tokens, errors=errors, outside=outside, right=fine)
        if fine:
            good.append((name, tokens, kernel))

    if mode != "check":
        time.sleep(REST_S)
        at, begin = 0, time.perf_counter()
        for i in range(ROUNDS):
            for name, tokens, kernel in reversed(good) if i % 2 else good:
                events = []
                for nrows, ncols in LAYER * LAYERS:
                    size = nrows * ncols // 256
                    at = at if at + size <= COPIES * len(weights) else 0
                    events.append(gpu.step(name, kernel, buffers, at, nrows, ncols))
                    at += size
                gpu.do("clFinish", gpu.queue)
                ms = [round(gpu.ms(event), 4) for event in events]
                say(program=name, tokens=tokens, round=i + 1, ms=[ms[k:k + len(LAYER)] for k in range(0, len(ms), len(LAYER))])
        say(begin=begin, end=time.perf_counter())
    say(done=True)


# ---------------------------------------------------------------- the verdicts

def key(x):
    return x["program"], x["tokens"]


def programs_table(found):
    """What the driver says about each program, and whether its results are right."""
    checks, notes = {key(x): x for x in found if "errors" in x}, []
    lines = ["| Program | Tokens | Compiled in, s | Code, KB | Registers | Spilled, bytes | Shared memory, bytes | Largest error |", "|---" * 8 + "|"]
    for x in found:
        if "build_s" not in x:
            continue
        c = checks.get(key(x))
        result = f"**refused, error {x['failed']}**" if "failed" in x else "not checked" if not c else f"{max(c['errors']):.0e}"
        if c and not c["right"]:
            result = f"**wrong: {result}{', and writes outside' * c['outside']}**"
        spill = x.get("spill", x.get("spill_size", ""))
        facts = [x["program"], x["tokens"], x["build_s"], x.get("code_kb", ""), x.get("grf_count", ""), spill, x.get("shared", ""), result]
        lines.append(f"| {' | '.join(map(str, facts))} |")
        if x["log"]:
            notes.append(f"- **{x['program']}, {x['tokens']} tokens. The compiler says:** {' '.join(x['log'].split())[:600]}")
    return [*lines, "", f"The error is the largest difference from numpy, against the largest result. Allowed: {TOLERANCE:.0e}. Spilled: what did not fit into the "
            "registers of a thread and goes through the memory.", *([""] if notes else []), *notes]


def layer_times(found):
    """{(program, tokens): [ms of the six steps, for every round]}: the median of each step, added up."""
    times = {}
    for x in found:
        if "round" in x:
            times.setdefault(key(x), []).append(sum(map(statistics.median, zip(*x["ms"]))))
    return times


def whole_pass(ms, tokens):
    return OTHER_MS + TOKEN_MS * (tokens - 8) + ms * MATRICES_MB / LAYER_MB


def times_table(found, times):
    lines = ["| Program | Tokens | Rows at once | Six steps, ms | 12,288 rows | 12,288 columns | GB/s | Whole pass, ms | Engine or expected, ms |", "|---" * 9 + "|"]
    for (name, tokens), ms in times.items():
        steps = [statistics.median(step) for step in zip(*(layer for x in found if "round" in x and key(x) == (name, tokens) for layer in x["ms"]))]
        lines.append(f"| {name} | {tokens} | {rows_at_once(name):,} | {many_tokens.with_range(ms, 2)} | {steps[0]:.3f} | {steps[2]:.3f} | "
                     f"{LAYER_MB / statistics.median(ms):.1f} | {many_tokens.with_range([whole_pass(x, tokens) for x in ms], 0)} | {ALL[name][1][tokens]} |")
    return [*lines, "", f"Medians of {ROUNDS} rounds, in brackets the lowest and the highest round. A round has {LAYERS} times the six steps. 12,288 rows and 12,288 "
            "columns: the time of a single such step, which reads 28.3 MB. GB/s: only the weights. Rows at once and whole pass: calculated, see the header of the "
            "program."]


def judge_gate(times):
    """Whether the controls behave as in the engine. Returns the lines of the verdict, and whether the lab counts."""
    lines, held = [], []
    for tokens, slower, faster, needed, engine in GATE:
        a, b = times.get((slower, tokens), []), times.get((faster, tokens), [])
        if len(a) != ROUNDS or len(b) != ROUNDS:
            return ["**The lab does not count,** because a control is missing."], False
        more, rounds = 100 * (statistics.median(a) / statistics.median(b) - 1), sum(x > y for x, y in zip(a, b))
        held.append(more >= needed and rounds >= SAME_DIRECTION)
        lines.append(f"- **{tokens} tokens, {slower} against {faster}:** {more:+.1f}% time, longer in {rounds} of {ROUNDS} rounds. Needed: at least {needed}%, and "
                     f"{SAME_DIRECTION} rounds. In the engine: {engine}%. **{'Held' if held[-1] else 'Missed'}.**")
    away = [100 * (whole_pass(statistics.median(times[name, n]), n) / CONTROLS[name][1][n] - 1) for name in (SMALL, LARGE) for n in (8, 16)]
    close = max(map(abs, away)) <= SCALE_PCT
    return [*lines, f"- **Whole passes of the controls with 2 rows** differ from the engine by {', '.join(f'{x:+.0f}' for x in away)}%. Up to {SCALE_PCT}% is allowed. "
            f"{'So the calculated passes count as a forecast.' if close else '**So only comparisons within the lab count, not its times.**'}", "",
            "**The lab counts.** The controls behave as in the engine." if all(held) else
            "**The lab does not count.** The controls do not behave as in the engine, so it says nothing about other programs."], all(held)


def judge_shared(times, counts):
    """The limits for the shared inputs."""
    def best(names, tokens):
        return min(((statistics.median(times[name, tokens]), name) for name in names if (name, tokens) in times), default=(None, None))
    found = {(kind, n): best(names, n) for kind, names in (("old", CONTROLS), ("new", SHARED)) for n in (8, 16)}
    if any(ms is None for ms, _ in found.values()):
        return ["**No verdict,** because programs are missing."]
    (old, control), (new, name) = found["old", 16], found["new", 16]
    less, rounds = 100 * (1 - new / old), sum(x < y for x, y in zip(times[name, 16], times[control, 16]))
    passed = less >= SAVES_PCT and rounds == ROUNDS
    longer = 100 * (found["new", 8][0] / found["old", 8][0] - 1)
    ways = {way: best([x for x in SHARED if f", {way}, " in x], 16)[0] or float("inf") for way in WAYS}
    way = WAYS[0] if ways[WAYS[0]] <= ways[WAYS[1]] * (1 + SAME_PCT / 100) else WAYS[1]
    close = [x for x in SHARED if f", {way}, " in x and (x, 16) in times and statistics.median(times[x, 16]) <= ways[way] * (1 + SAME_PCT / 100)]
    return [*([] if counts else ["**What follows does not count,** because the gate was missed.", ""]),
            f"- **{'Passed' if passed else 'Not passed'} with 16 tokens.** The best program ({name}) needs {less:.1f}% less time than the best control ({control}), and less "
            f"in {rounds} of {ROUNDS} rounds. Needed: at least {SAVES_PCT}%, and every round. Whole pass, calculated: {whole_pass(new, 16):.0f} instead of "
            f"{whole_pass(old, 16):.0f} ms.",
            f"- **With 8 tokens,** the best program ({found['new', 8][1]}) takes {longer:+.1f}% time against the best control ({found['old', 8][1]}). Up to "
            f"+{LONGER_PCT}% would do to replace it. Whole pass, calculated: {whole_pass(found['new', 8][0], 8):.0f} instead of {whole_pass(found['old', 8][0], 8):.0f} ms.",
            f"- **For a patch: {min(close, key=rows_at_once)}.** With 16 tokens, the best six steps take " + " and ".join(f"{ms:.2f} ms by {x}" for x, ms in ways.items())
            + f". Within {SAME_PCT}%, the {WAYS[0]} is taken, and of the numbers of threads the one with the fewest rows at once."]


def run(s, mode):
    cmd = [passes.READERS["ram-py"][0], "-I", "-B", "engines/patches/kernel_lab.py", CHILD, mode]  # the Python with numpy
    out, log = s.finish(*s.start("lab", cmd, {"NEO_CACHE_PERSISTENT": "0"}), LIMIT_S, must_pass=False)
    found = [json.loads(line) for line in out.splitlines() if line.startswith("{") and line.endswith("}")]
    device, times = next((x for x in found if "device" in x), None), layer_times(found)
    if device:
        s.save("The programs", [f"{device['device']}, driver {device['driver']}, {device['units']} units, at most {device['shared_kb']} KB of shared memory for a group."
                                + f" **The driver does not name: {', '.join(device['missing'])}.**" * bool(device["missing"]), "", *programs_table(found)])
        for x in found:
            if "failed" in x or x.get("right") is False:
                (s.folder / f"{x['program'].replace(',', '').replace(' ', '-')}-{x['tokens']}.cl").write_text(source(*key(x)), encoding="utf-8", newline="\n")
    if times:
        s.save("The times", times_table(found, times))
        lines, counts = judge_gate(times)
        s.save("The gate", lines)
        s.save("Shared inputs", judge_shared(times, counts))
        for x in found:
            if "begin" in x:
                s.save("Meanwhile", [f"{x['end'] - x['begin']:.0f} s of timing. Clock of the graphics unit: {s.during('gpu_mhz', x['begin'], x['end']):.0f} MHz, power of the "
                                     f"chip: {s.during('chip_w', x['begin'], x['end']):.0f} W, TZS1: {s.during('tzs1_c', x['begin'], x['end']):.0f} °C (medians)."])
    if not any("done" in x for x in found):
        raise passes.Ended(f"the lab did not get to its end. {LIMIT_S} s are allowed. Its last messages: {' '.join(s.clean(log[-1500:]).split()) or 'none'}")


def main():
    mode = " ".join(sys.argv[1:]) or "test"
    if mode not in ("test", "check"):
        raise SystemExit(__doc__)
    with passes.session("kernel-lab" + "-check" * (mode == "check"), MINUTES) as s:
        if mode != "check":
            many_tokens.check_memory(s)
        run(s, mode)
        passes.ready()  # if the lid was closed or the charger pulled out meanwhile, nothing here counts


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == [CHILD]:
        child(sys.argv[2])
    else:
        try:
            main()
        except (passes.Ended, passes.bench.RunError) as e:
            raise SystemExit(str(e))
