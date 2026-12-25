# passes.py state

2026-12-25 03:10, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## Patch 0003: the state goes straight into the cache

| Run | 1 token, ms | against control | 8 tokens, ms | against control | TZS1 |
|---|---|---|---|---|---|
| control | 168.7 | -1.3% | 192.6 | -0.4% | 59.9 |
| state straight into the cache | 163.2 | -3.9% | 188.6 | -2.3% | 60.9 |
| control | 170.9 | +1.1% | 193.4 | +0.4% | 60.9 |
| state straight into the cache | 162.7 | -4.4% | 189.3 | -1.9% | 60.9 |
| control | 169.4 | -0.1% | 192.6 | -0.3% | 60.9 |
| state straight into the cache | 163.9 | -2.9% | 188.3 | -2.3% | 60.9 |
| control | 168.3 | -0.5% | 193.0 | +0.3% | 60.9 |
| state straight into the cache | 164.1 | -2.7% | 189.4 | -1.6% | 60.9 |
| control | 169.0 | +0.4% | 192.1 | -0.4% | 60.9 |

Control rows show how much two identical runs differ. A variant counts only if it differs by clearly more.

**Passed.** A pass of 8 tokens takes -3.9 ms (-2.0%) on average, and it is shorter in 4 of 4 pairs. Needed: at least 2 ms less, and shorter in every pair.
