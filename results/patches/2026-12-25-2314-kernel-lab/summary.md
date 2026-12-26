# passes.py kernel-lab

2026-12-25 23:16, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 12075 MiB | 171.1 ms | TZS0 47.9 C and TZS1 43.9 C after 43 s |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## The programs

Intel(R) Graphics, driver 32.0.101.8508, 128 units, at most 64 KB of shared memory for a group. **The driver does not name: cl_khr_subgroups.**

| Program | Tokens | Compiled in, s | Code, KB | Registers | Spilled, bytes | Shared memory, bytes | Largest error |
|---|---|---|---|---|---|---|---|
| 2 rows, small groups | 8 | 0.7 | 35.7 | 128 | 0 | 0 | 1e-07 |
| 2 rows, small groups | 16 | 1.0 | 62.6 | 128 | 0 | 0 | 1e-07 |
| 2 rows, large groups | 8 | 0.6 | 35.5 | 128 | 0 | 2048 | 9e-08 |
| 2 rows, large groups | 16 | 0.9 | 61.0 | 128 | 0 | 4096 | 1e-07 |
| 4 rows, small groups | 16 | 1.6 | 109.1 | 128 | 800 | 0 | 1e-07 |
| shared inputs, broadcast, 4 threads | 8 | 0.5 | 17.8 | 128 | 0 | 1024 | 1e-07 |
| shared inputs, broadcast, 4 threads | 16 | 0.8 | 31.8 | 128 | 0 | 2048 | 2e-07 |
| shared inputs, address, 4 threads | 8 | 0.5 | 18.4 | 128 | 0 | 1024 | 1e-07 |
| shared inputs, address, 4 threads | 16 | 0.8 | 33.4 | 128 | 0 | 2048 | 2e-07 |
| shared inputs, broadcast, 8 threads | 8 | 0.5 | 17.8 | 128 | 0 | 2048 | 9e-08 |
| shared inputs, broadcast, 8 threads | 16 | 0.8 | 31.9 | 128 | 0 | 4096 | 9e-08 |
| shared inputs, address, 8 threads | 8 | 0.5 | 18.4 | 128 | 0 | 2048 | 9e-08 |
| shared inputs, address, 8 threads | 16 | 0.8 | 33.4 | 128 | 0 | 4096 | 9e-08 |
| shared inputs, broadcast, 16 threads | 8 | 0.5 | 18.1 | 128 | 0 | 4096 | 1e-07 |
| shared inputs, broadcast, 16 threads | 16 | 0.8 | 32.1 | 128 | 0 | 8192 | 2e-07 |
| shared inputs, address, 16 threads | 8 | 0.5 | 18.8 | 128 | 0 | 4096 | 1e-07 |
| shared inputs, address, 16 threads | 16 | 0.8 | 33.6 | 128 | 0 | 8192 | 2e-07 |
| shared inputs, broadcast, 32 threads | 8 | 0.4 | 11.3 | 128 | 0 | 8192 | 2e-07 |
| shared inputs, broadcast, 32 threads | 16 | 0.5 | 18.3 | 128 | 0 | 16384 | 2e-07 |
| shared inputs, address, 32 threads | 8 | 0.4 | 11.7 | 128 | 0 | 8192 | 2e-07 |
| shared inputs, address, 32 threads | 16 | 0.5 | 19.2 | 128 | 0 | 16384 | 2e-07 |
| 2 rows, large groups, 4 places instead of 32 | 16 | 0.9 | 60.9 | 128 | 0 | 512 | 1e-07 |
| 2 rows, small groups, shared memory without need | 16 | 0.9 | 62.9 | 128 | 0 | 1024 | 1e-07 |
| 2 rows, small groups, 32 weights at a time | 8 | 0.7 | 47.4 | 128 | 0 | 0 | 1e-07 |
| 2 rows, small groups, 32 weights at a time | 16 | 1.2 | 83.9 | 128 | 0 | 0 | 1e-07 |
| shared inputs, broadcast, 1 thread | 16 | 0.8 | 31.8 | 128 | 0 | 0 | 4e-07 |
| shared inputs, broadcast, 8 threads, 128 weights at a time | 16 | 0.7 | 30.9 | 128 | 0 | 4096 | 9e-08 |
| shared inputs, address, 8 threads, 128 weights at a time | 16 | 0.7 | 33.1 | 128 | 0 | 4096 | 9e-08 |
| shared inputs, block reads, 8 threads | 16 | 0.7 | 31.5 | 128 | 0 | 4096 | 9e-08 |

The error is the largest difference from numpy, against the largest result. Allowed: 1e-04. Spilled: what did not fit into the registers of a thread and goes through the memory.

- **2 rows, small groups, 8 tokens. The compiler says:** 1:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 1:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **2 rows, small groups, 16 tokens. The compiler says:** 2:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 2:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **2 rows, large groups, 8 tokens. The compiler says:** 3:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 3:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **2 rows, large groups, 16 tokens. The compiler says:** 4:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 4:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **4 rows, small groups, 16 tokens. The compiler says:** 5:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 5:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^ warning: kernel matrix_step compiled SIMD8 allocated 128 regs and spilled around 25
- **shared inputs, broadcast, 4 threads, 8 tokens. The compiler says:** 6:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 6:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, broadcast, 4 threads, 16 tokens. The compiler says:** 7:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 7:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, address, 4 threads, 8 tokens. The compiler says:** 8:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 8:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, address, 4 threads, 16 tokens. The compiler says:** 9:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 9:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, broadcast, 8 threads, 8 tokens. The compiler says:** 10:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 10:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, broadcast, 8 threads, 16 tokens. The compiler says:** 11:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 11:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, address, 8 threads, 8 tokens. The compiler says:** 12:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 12:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, address, 8 threads, 16 tokens. The compiler says:** 13:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 13:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, broadcast, 16 threads, 8 tokens. The compiler says:** 14:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 14:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, broadcast, 16 threads, 16 tokens. The compiler says:** 15:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 15:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, address, 16 threads, 8 tokens. The compiler says:** 16:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 16:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, address, 16 threads, 16 tokens. The compiler says:** 17:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 17:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, broadcast, 32 threads, 8 tokens. The compiler says:** 18:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 18:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, broadcast, 32 threads, 16 tokens. The compiler says:** 19:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 19:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, address, 32 threads, 8 tokens. The compiler says:** 20:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 20:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, address, 32 threads, 16 tokens. The compiler says:** 21:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 21:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **2 rows, large groups, 4 places instead of 32, 16 tokens. The compiler says:** 22:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 22:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **2 rows, small groups, shared memory without need, 16 tokens. The compiler says:** 23:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 23:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **2 rows, small groups, 32 weights at a time, 8 tokens. The compiler says:** 24:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 24:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **2 rows, small groups, 32 weights at a time, 16 tokens. The compiler says:** 25:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 25:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, broadcast, 1 thread, 16 tokens. The compiler says:** 26:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 26:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, broadcast, 8 threads, 128 weights at a time, 16 tokens. The compiler says:** 27:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 27:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, address, 8 threads, 128 weights at a time, 16 tokens. The compiler says:** 28:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 28:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **shared inputs, block reads, 8 threads, 16 tokens. The compiler says:** 29:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 29:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^

## The times

| Program | Tokens | Rows at once | Six steps, ms | 12,288 rows | 12,288 columns | GB/s | Whole pass, ms | Engine or expected, ms |
|---|---|---|---|---|---|---|---|---|
| 2 rows, small groups | 8 | 2,048 | 3.98 (3.97 to 4.04) | 0.909 | 0.938 | 30.8 | 173 (173 to 176) | 183 |
| 2 rows, small groups | 16 | 2,048 | 4.44 (4.40 to 4.50) | 0.994 | 1.094 | 27.6 | 194 (192 to 196) | 214 |
| 2 rows, large groups | 8 | 512 | 3.55 (3.51 to 3.93) | 0.821 | 0.803 | 34.6 | 158 (157 to 172) | 174 |
| 2 rows, large groups | 16 | 512 | 3.66 (3.65 to 3.69) | 0.833 | 0.868 | 33.6 | 166 (166 to 167) | 259 |
| 4 rows, small groups | 16 | 4,096 | 7.34 (7.28 to 7.39) | 1.705 | 1.651 | 16.7 | 294 (292 to 296) | 338 |
| shared inputs, broadcast, 4 threads | 8 | 2,048 | 3.62 (3.62 to 3.67) | 0.817 | 0.889 | 33.8 | 161 (161 to 163) | 182 |
| shared inputs, broadcast, 4 threads | 16 | 2,048 | 3.68 (3.68 to 3.74) | 0.834 | 0.871 | 33.3 | 167 (167 to 169) | 188 |
| shared inputs, address, 4 threads | 8 | 2,048 | 3.65 (3.64 to 3.78) | 0.819 | 0.899 | 33.6 | 162 (162 to 167) | 182 |
| shared inputs, address, 4 threads | 16 | 2,048 | 3.81 (3.71 to 3.94) | 0.853 | 0.885 | 32.2 | 171 (168 to 176) | 188 |
| shared inputs, broadcast, 8 threads | 8 | 1,024 | 3.64 (3.60 to 3.68) | 0.821 | 0.871 | 33.7 | 162 (160 to 163) | 172 |
| shared inputs, broadcast, 8 threads | 16 | 1,024 | 3.68 (3.68 to 3.69) | 0.841 | 0.861 | 33.3 | 167 (167 to 168) | 179 |
| shared inputs, address, 8 threads | 8 | 1,024 | 3.62 (3.61 to 3.68) | 0.823 | 0.875 | 33.9 | 161 (161 to 163) | 172 |
| shared inputs, address, 8 threads | 16 | 1,024 | 3.73 (3.70 to 3.94) | 0.848 | 0.876 | 32.9 | 169 (168 to 176) | 179 |
| shared inputs, broadcast, 16 threads | 8 | 512 | 3.64 (3.53 to 3.80) | 0.812 | 0.853 | 33.7 | 162 (158 to 167) | 167 |
| shared inputs, broadcast, 16 threads | 16 | 512 | 3.65 (3.64 to 3.67) | 0.832 | 0.836 | 33.6 | 166 (166 to 167) | 174 |
| shared inputs, address, 16 threads | 8 | 512 | 3.60 (3.56 to 3.77) | 0.816 | 0.850 | 34.1 | 160 (159 to 166) | 167 |
| shared inputs, address, 16 threads | 16 | 512 | 3.69 (3.66 to 4.59) | 0.844 | 0.848 | 33.2 | 167 (166 to 199) | 174 |
| shared inputs, broadcast, 32 threads | 8 | 256 | 3.55 (3.51 to 3.70) | 0.804 | 0.814 | 34.5 | 159 (157 to 164) | 165 |
| shared inputs, broadcast, 32 threads | 16 | 256 | 3.65 (3.64 to 3.69) | 0.842 | 0.810 | 33.6 | 166 (166 to 168) | 172 |
| shared inputs, address, 32 threads | 8 | 256 | 3.55 (3.50 to 3.80) | 0.808 | 0.823 | 34.6 | 158 (157 to 167) | 165 |
| shared inputs, address, 32 threads | 16 | 256 | 3.66 (3.59 to 4.58) | 0.837 | 0.812 | 33.5 | 166 (164 to 198) | 172 |
| 2 rows, large groups, 4 places instead of 32 | 16 | 512 | 3.70 (3.69 to 3.89) | 0.856 | 0.835 | 33.2 | 168 (167 to 174) | 259, or about 200 if the room is the reason |
| 2 rows, small groups, shared memory without need | 16 | 2,048 | 4.66 (4.65 to 4.67) | 0.908 | 1.567 | 26.3 | 201 (201 to 201) | about 260 if the cache is the reason, or 214 |
| 2 rows, small groups, 32 weights at a time | 8 | 2,048 | 3.68 (3.63 to 4.27) | 0.853 | 0.815 | 33.3 | 163 (161 to 183) | 177 |
| 2 rows, small groups, 32 weights at a time | 16 | 2,048 | 3.89 (3.81 to 4.63) | 0.889 | 0.905 | 31.5 | 174 (171 to 200) | 192 |
| shared inputs, broadcast, 1 thread | 16 | 8,192 | 4.69 (4.66 to 4.83) | 0.975 | 1.327 | 26.1 | 202 (201 to 207) | 208, because 8,192 rows are read at the same time |
| shared inputs, broadcast, 8 threads, 128 weights at a time | 16 | 1,024 | 4.48 (4.43 to 5.39) | 0.896 | 1.340 | 27.4 | 195 (193 to 226) | 178 |
| shared inputs, address, 8 threads, 128 weights at a time | 16 | 1,024 | 4.44 (4.37 to 4.71) | 0.875 | 1.339 | 27.7 | 193 (191 to 203) | 178 |
| shared inputs, block reads, 8 threads | 16 | 1,024 | 3.71 (3.70 to 4.01) | 0.845 | 0.874 | 33.1 | 168 (168 to 179) | 179. Vulkan has no such reads |

Medians of 8 rounds, in brackets the lowest and the highest round. A round has 12 times the six steps. 12,288 rows and 12,288 columns: the time of a single such step, which reads 28.3 MB. GB/s: only the weights. Rows at once and whole pass: calculated, see the header of the program.

## The gate

- **8 tokens, 2 rows, small groups against 2 rows, large groups:** +12.1% time, longer in 8 of 8 rounds. Needed: at least 2%, and 6 rounds. In the engine: 6%. **Held.**
- **16 tokens, 2 rows, large groups against 2 rows, small groups:** -17.7% time, longer in 0 of 8 rounds. Needed: at least 10%, and 6 rounds. In the engine: 26%. **Missed.**
- **16 tokens, 4 rows, small groups against 2 rows, small groups:** +65.2% time, longer in 8 of 8 rounds. Needed: at least 30%, and 6 rounds. In the engine: 71%. **Held.**
- **Whole passes of the controls with 2 rows** differ from the engine by -5, -10, -9, -36%. Up to 10% is allowed. **So only comparisons within the lab count, not its times.**

**The lab does not count.** The controls do not behave as in the engine, so it says nothing about other programs.

## Shared inputs

**What follows does not count,** because the gate was missed.

- **Not passed with 16 tokens.** The best program (shared inputs, broadcast, 16 threads) needs 0.2% less time than the best control (2 rows, large groups), and less in 7 of 8 rounds. Needed: at least 10%, and every round. Whole pass, calculated: 166 instead of 166 ms.
- **With 8 tokens,** the best program (shared inputs, address, 32 threads) takes +0.0% time against the best control (2 rows, large groups). Up to +3% would do to replace it. Whole pass, calculated: 158 instead of 158 ms.
- **For a patch: shared inputs, broadcast, 32 threads.** With 16 tokens, the best six steps take 3.65 ms by broadcast and 3.66 ms by address. Within 3%, the broadcast is taken, and of the numbers of threads the one with the fewest rows at once.

## Meanwhile

11 s of timing. Clock of the graphics unit: 1950 MHz, power of the chip: 27 W, TZS1: 47 °C (medians).
