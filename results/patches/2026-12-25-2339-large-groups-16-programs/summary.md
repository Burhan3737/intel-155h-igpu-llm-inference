# passes.py large-groups-16-programs

2026-12-25 23:39, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## What the driver says about the programs

| Groups | Tokens | Merged | Programs | Instruction Count | Basic Block Count | Scratch Memory Size | Loop Count | Workgroup Memory Size |
|---|---|---|---|---|---|---|---|---|
| large groups | 8 | no | 4 | 6724 to 9719 | 69 to 454 | 0 | 2 to 66 | 2048 |
| large groups | 8 | yes | 10 | 6725 to 9860 | 69 to 458 | 0 | 2 to 66 | 2048 |
| large groups | 16 | no | 4 | 11596 to 14800 | 68 to 716 | 0 to 5120 | 2 to 114 | 4096 |
| large groups | 16 | yes | 10 | 11610 to 15000 | 68 to 720 | 0 to 5120 | 2 to 114 | 4096 |
| small groups | 8 | no | 4 | 6781 to 9046 | 80 to 397 | 0 | 2 to 50 | 0 |
| small groups | 8 | yes | 10 | 6825 to 9147 | 80 to 405 | 0 | 2 to 50 | 0 |
| small groups | 16 | no | 4 | 12155 to 14249 | 112 to 629 | 0 to 6144 | 2 to 82 | 0 |
| small groups | 16 | yes | 10 | 12226 to 14577 | 112 to 645 | 0 to 6144 | 2 to 82 | 0 |

The lowest and the highest value of all formats and sizes.

**Registers are not the cause:** with 16 tokens, large groups have 5120 bytes of scratch memory, and small ones 6144.
