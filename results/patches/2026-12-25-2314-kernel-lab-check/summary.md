# passes.py kernel-lab-check

2026-12-25 23:14, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The programs

Intel(R) Graphics, driver 32.0.101.8508, 128 units, at most 64 KB of shared memory for a group. **The driver does not name: cl_khr_subgroups.**

| Program | Tokens | Compiled in, s | Code, KB | Registers | Spilled, bytes | Shared memory, bytes | Largest error |
|---|---|---|---|---|---|---|---|
| 2 rows, small groups | 8 | 1.1 | 35.7 | 128 | 0 | 0 | 1e-07 |
| 2 rows, small groups | 16 | 1.3 | 62.6 | 128 | 0 | 0 | 1e-07 |
| 2 rows, large groups | 8 | 1.1 | 35.5 | 128 | 0 | 2048 | 9e-08 |
| 2 rows, large groups | 16 | 1.4 | 61.0 | 128 | 0 | 4096 | 1e-07 |
| 4 rows, small groups | 16 | 1.6 | 109.1 | 128 | 800 | 0 | 1e-07 |
| shared inputs, broadcast, 4 threads | 8 | 0.6 | 17.8 | 128 | 0 | 1024 | 1e-07 |
| shared inputs, broadcast, 4 threads | 16 | 0.8 | 31.8 | 128 | 0 | 2048 | 2e-07 |
| shared inputs, address, 4 threads | 8 | 0.6 | 18.4 | 128 | 0 | 1024 | 1e-07 |
| shared inputs, address, 4 threads | 16 | 0.8 | 33.4 | 128 | 0 | 2048 | 2e-07 |
| shared inputs, broadcast, 8 threads | 8 | 0.5 | 17.8 | 128 | 0 | 2048 | 9e-08 |
| shared inputs, broadcast, 8 threads | 16 | 0.8 | 31.9 | 128 | 0 | 4096 | 9e-08 |
| shared inputs, address, 8 threads | 8 | 0.6 | 18.4 | 128 | 0 | 2048 | 9e-08 |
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
| 2 rows, small groups, 32 weights at a time | 16 | 1.1 | 83.9 | 128 | 0 | 0 | 1e-07 |
| shared inputs, broadcast, 1 thread | 16 | 0.8 | 31.8 | 128 | 0 | 0 | 4e-07 |
| shared inputs, broadcast, 8 threads, 128 weights at a time | 16 | 0.7 | 30.9 | 128 | 0 | 4096 | 9e-08 |
| shared inputs, address, 8 threads, 128 weights at a time | 16 | 0.7 | 33.1 | 128 | 0 | 4096 | 9e-08 |
| shared inputs, block reads, 8 threads | 16 | 0.8 | 31.5 | 128 | 0 | 4096 | 9e-08 |

The error is the largest difference from numpy, against the largest result. Allowed: 1e-04. Spilled: what did not fit into the registers of a thread and goes through the memory.

- **2 rows, small groups, 8 tokens. The compiler says:** 1:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 1:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **2 rows, small groups, 16 tokens. The compiler says:** 4:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 4:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **2 rows, large groups, 8 tokens. The compiler says:** 2:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 2:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
- **2 rows, large groups, 16 tokens. The compiler says:** 3:2:26: warning: unknown OpenCL extension 'cl_khr_integer_dot_product' - ignoring #pragma OPENCL EXTENSION cl_khr_integer_dot_product : enable ^ 3:14:26: warning: unknown OpenCL extension 'cl_intel_required_subgroup_size' - ignoring #pragma OPENCL EXTENSION cl_intel_required_subgroup_size : enable ^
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
