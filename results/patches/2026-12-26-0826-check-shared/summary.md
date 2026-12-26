# passes.py check-shared

2026-12-26 08:27, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The engine and the device

Build: `engines/llama.cpp-b13683-shared-trees`, its ggml-vulkan.dll has the SHA-256 `8dedcb0c017f9ec8`...

Intel(R) Graphics. The driver allows 64 threads (maxComputeWorkgroupSubgroups), 1,024 workers and 49,152 bytes of shared memory in a group. A thread has 8 to 32 workers. It offers statistics about compiled programs.

- **32 threads per group:** allowed.
- **64 threads per group:** allowed.
- **128 threads per group:** it needs 128 threads in a group, and the driver allows 64; it needs 65,536 bytes of shared memory with 16 tokens, and the driver allows 49,152.

## Single steps with the new program

| Format | Real sizes | 1 to 33 rows | 1025 to 1031 rows | Other widths | Merged steps | Programs | Merged programs | Spills | Slowest reading, GB/s |
|---|---|---|---|---|---|---|---|---|---|
| q4_K | 3e-07 | 1e-07 | 3e-07 | 2e-07 | 2e-07 | 15 | 16 | 0 | 31 |
| q5_K | 3e-07 | 2e-07 | 3e-07 | 3e-07 | 3e-07 | 15 | 16 | 0 | 28 |
| q6_K | 3e-07 | 2e-07 | 4e-07 | 2e-07 | 4e-07 | 15 | 16 | 0 | 32 |
| q4_0 | 7e-07 | 2e-07 | 5e-07 | 3e-07 | 5e-07 | 15 | 16 | 0 | 31 |

The first five columns have the largest difference from today's program, against the largest result of the step. Allowed: 2e-05.

What the driver says about a program: Basic Block Count, Instruction Count, Loop Count, Scratch Memory Size, Workgroup Memory Size.

## Whole passes of the 9B

| Tokens | Usual difference of the scores, small groups | Another best token, by | Usual difference, shared inputs | Another best token, by |
|---|---|---|---|---|
| 2 | 0.0404 | 0.000 | 0.0520 | 0.000 |
| 4 | 0.0603 | 0.000 | 0.0516 | 0.000 |
| 5 | 0.0438 | 0.012 | 0.0412 | 0.000 |
| 6 | 0.0482 | 0.000 | 0.0425 | 0.000 |
| 8 | 0.0589 | 0.000 | 0.0635 | 0.000 |
| 9 | 0.0645 | 0.000 | 0.0541 | 0.000 |
| 12 | 0.0672 | 0.002 | 0.0467 | 0.000 |
| 16 | 0.0613 | 0.000 | 0.0520 | 0.000 |

Two passes of each size, compared with today's program in P7's shape. Of their tokens, the one with the largest value counts. Allowed: 0.2117 for the usual difference (root mean square over the whole vocabulary), and 0.32 for another best token. 0 means that the best token is the same.

- **Merged programs:** 64 with shared inputs, and 29 with today's programs. P7's shape alone has 93, small groups have 93.

## Verdict

- **The device: passed.** 
- **Without switches: passed.** 
- **Format q4_K: passed.** 
- **Format q5_K: passed.** 
- **Format q6_K: passed.** 
- **Format q4_0: passed.** 
- **Whole passes: passed.** 

**Everything passed** for engines/llama.cpp-b13683-shared-trees with 32 threads per group.
