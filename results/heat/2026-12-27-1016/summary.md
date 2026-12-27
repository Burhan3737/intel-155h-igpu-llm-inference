# Heat test `cores`, 2026-12-27 10:16 (UTC-0500)

`server-igpu-dflux` wrote without pauses. One RAM stick, lid open, charger connected. A diagnosis: no speed from it is a result. Predictions and limits: `experiments/LEDGER.md`, E108, E110, E116 and E118.

A phase of 12 minutes shows about 87% (model A) or 64% (model B) of what a change of heat does in the end.

- engine on the low-power cores: 354 instead of 346 ms per round, so 2.1% longer. Chip 21.2 instead of 21.3 W, graphics unit 1948 instead of 1939 MHz, TZS1 56.0 instead of 56.0 °C
  - **NOISE**. Up to 3% could hide in it, which would be 3.4 to 4.7% in the end

**A rehearsal with 17% of the time: the verdict means nothing.**

Before the phases, it wrote for 97 s. In the last 2 minutes of that, 34% of the readings were slow (at least 30% wanted). Other programs used 1.9% of the processor. A pass of 4 tokens took 176 ms, normal are 175 to 179.

Lenovo's own mode was automatic at the start and automatic at the end.

| Last 3 minutes of | GB/s | Readings below 19.5 GB/s, slow ones, above 22.3 | Levels, and readings within 0.5 GB/s | ms per round | GB per round | Chip, cores, graphics unit | Its clock | TZS0, TZS1 | At the end: its clock, TZS1, change of TZS1 within a minute | Halfway: Lenovo's mode |
|---|---|---|---|---|---|---|---|---|---|---|
| as it is | 20.2 | 33, 56 and 11% | 17.8 (16%), 19.8 (56%) | 340 | 6.9 | 21.5, 2.2, 13.4 W | 1950 MHz | 70, 56 °C | 1950 MHz, 55.9 °C, +0.0 °C | automatic |
| engine on the low-power cores | 19.6 | 34, 61 and 5% | 19.9 (59%) | 354 | 6.9 | 21.2, 2.0, 13.1 W | 1948 MHz | 69, 56 °C | 1950 MHz, 56.0 °C, +0.1 °C | automatic |
| as it is | 19.5 | 33, 65 and 2% | 18.0 (16%), 19.9 (62%) | 353 | 6.9 | 21.1, 2.2, 13.1 W | 1928 MHz | 69, 56 °C | 1950 MHz, 56.3 °C, +0.3 °C | automatic |

| Phase | Minutes | GB/s | ms per round | Levels, and readings within 0.5 GB/s | Readings below 19.5 GB/s | Chip | Graphics unit | TZS1 |
|---|---|---|---|---|---|---|---|---|
| as it is | 0 to 2 | 20.4 | 338 | 17.9 (16%), 19.8 (55%) | 32% | 21.5 W | 1950 MHz | 56 °C |
| engine on the low-power cores | 0 to 2 | 19.7 | 352 | 17.9 (11%), 19.9 (57%) | 34% | 21.3 W | 1935 MHz | 56 °C |
| as it is | 0 to 2 | 19.6 | 350 | 18.0 (16%), 19.9 (60%) | 34% | 21.1 W | 1931 MHz | 56 °C |

| After the switch to | first 10 s | first 30 s | minute 2 |
|---|---|---|---|
| engine on the low-power cores | 19.6 GB/s, 356 ms | 19.4 GB/s, 357 ms | 19.6 GB/s, 353 ms |
| as it is | 19.8 GB/s, 344 ms | 19.8 GB/s, 344 ms | 19.5 GB/s, 353 ms |
