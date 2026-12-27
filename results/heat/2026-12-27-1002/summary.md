# Heat test `host`, 2026-12-27 10:02 (UTC-0500)

`server-igpu-dflux` wrote without pauses. One RAM stick, lid open, charger connected. A diagnosis: no speed from it is a result. Predictions and limits: `experiments/LEDGER.md`, E108, E110, E116 and E118.

A phase of 12 minutes shows about 87% (model A) or 64% (model B) of what a change of heat does in the end.

- power mode "Best power efficiency": 285 instead of 274 ms per round, so 4.0% longer. Chip 22.3 instead of 24.0 W, graphics unit 1938 instead of 1940 MHz, TZS1 55.9 instead of 56.0 °C
  - **SLOWER**
- power mode "Best performance": 333 instead of 326 ms per round, so 2.0% longer. Chip 23.2 instead of 22.0 W, graphics unit 1912 instead of 1944 MHz, TZS1 56.9 instead of 56.5 °C
  - Lenovo's own mode did not follow, it was automatic before and during this phase. So this probably tested only the processor's settings, and it says nothing about the fan
  - **NOISE**. Up to 3% could hide in it, which would be 3.4 to 4.7% in the end
- 2 minutes were too short for phase 1, as it is: in its last minute, TZS1 still changed by +1.1 °C

**A rehearsal with 17% of the time: the verdict means nothing.**

Before the phases, it wrote for 123 s. In the last 2 minutes of that, 0% of the readings were slow (at least 30% wanted). Other programs used 2.5% of the processor. A pass of 4 tokens took 175 ms, normal are 175 to 179.

Lenovo's own mode was automatic at the start and automatic at the end.

| Last 3 minutes of | GB/s | Readings below 19.5 GB/s, slow ones, above 22.3 | Levels, and readings within 0.5 GB/s | ms per round | GB per round | Chip, cores, graphics unit | Its clock | TZS0, TZS1 | At the end: its clock, TZS1, change of TZS1 within a minute | Halfway: Lenovo's mode |
|---|---|---|---|---|---|---|---|---|---|---|
| as it is | 28.8 | 0, 0 and 100% | none | 235 | 6.8 | 25.6, 2.6, 16.6 W | 1932 MHz | 74, 55 °C | 1950 MHz, 55.9 °C, +1.1 °C | automatic |
| power mode "Best power efficiency" | 23.9 | 21, 27 and 52% | 19.7 (23%) | 285 | 6.8 | 22.3, 1.4, 14.7 W | 1938 MHz | 72, 56 °C | 1950 MHz, 55.9 °C, +0.0 °C | automatic |
| as it is | 21.8 | 27, 44 and 30% | 17.9 (12%), 19.8 (41%) | 313 | 6.8 | 22.4, 2.3, 14.1 W | 1948 MHz | 71, 57 °C | 1935 MHz, 56.5 °C, -0.2 °C | automatic |
| power mode "Best performance" | 20.6 | 31, 56 and 13% | 19.8 (55%) | 333 | 6.8 | 23.2, 3.9, 13.5 W | 1912 MHz | 71, 57 °C | 1928 MHz, 56.9 °C, +0.0 °C | automatic |
| as it is | 20.2 | 33, 56 and 11% | 19.8 (56%) | 339 | 6.9 | 21.6, 2.3, 13.5 W | 1940 MHz | 70, 56 °C | 1950 MHz, 56.5 °C, +0.1 °C | automatic |

| Phase | Minutes | GB/s | ms per round | Levels, and readings within 0.5 GB/s | Readings below 19.5 GB/s | Chip | Graphics unit | TZS1 |
|---|---|---|---|---|---|---|---|---|
| as it is | 0 to 2 | 28.9 | 235 | none | 0% | 25.6 W | 1937 MHz | 55 °C |
| power mode "Best power efficiency" | 0 to 2 | 24.9 | 274 | 19.7 (18%) | 16% | 22.8 W | 1938 MHz | 56 °C |
| as it is | 0 to 2 | 22.1 | 309 | 19.8 (40%) | 26% | 22.5 W | 1941 MHz | 57 °C |
| power mode "Best performance" | 0 to 2 | 21.0 | 327 | 19.8 (51%) | 29% | 23.4 W | 1923 MHz | 57 °C |
| as it is | 0 to 2 | 20.4 | 336 | 17.9 (16%), 19.8 (54%) | 33% | 21.7 W | 1940 MHz | 57 °C |

| After the switch to | first 10 s | first 30 s | minute 2 |
|---|---|---|---|
| power mode "Best power efficiency" | 28.4 GB/s, 240 ms | 27.4 GB/s, 249 ms | 23.8 GB/s, 286 ms |
| as it is | 23.0 GB/s, 298 ms | 22.8 GB/s, 300 ms | 21.9 GB/s, 312 ms |
| power mode "Best performance" | 20.8 GB/s, 329 ms | 21.3 GB/s, 322 ms | 20.6 GB/s, 333 ms |
| as it is | 19.7 GB/s, 343 ms | 20.6 GB/s, 331 ms | 20.3 GB/s, 339 ms |
