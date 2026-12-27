# Heat test `efficiency`, 2026-12-27 10:25 (UTC-0500)

`server-igpu-dflux` wrote without pauses. One RAM stick, lid open, charger connected. A diagnosis: no speed from it is a result. Predictions and limits: `experiments/LEDGER.md`, E108, E110, E116 and E118.

A phase of 12 minutes shows about 87% (model A) or 64% (model B) of what a change of heat does in the end.

- power mode "Best power efficiency": 344 instead of 350 ms per round, so 1.7% shorter. Chip 20.3 instead of 21.0 W, graphics unit 1950 instead of 1936 MHz, TZS1 54.9 instead of 55.9 °C
  - **NOISE**. Up to 3% could hide in it, which would be 3.4 to 4.7% in the end

Before the phases, it wrote for 190 s. In the last 2 minutes of that, 30% of the readings were slow (at least 30% wanted). Other programs used 1.2% of the processor. A pass of 4 tokens took 176 ms, normal are 175 to 179.

Lenovo's own mode was automatic at the start and automatic at the end.

| Last 3 minutes of | GB/s | Readings below 19.5 GB/s, slow ones, above 22.3 | Levels, and readings within 0.5 GB/s | ms per round | GB per round | Chip, cores, graphics unit | Its clock | TZS0, TZS1 | At the end: its clock, TZS1, change of TZS1 within a minute | Halfway: Lenovo's mode |
|---|---|---|---|---|---|---|---|---|---|---|
| as it is | 19.6 | 34, 64 and 2% | 19.9 (60%) | 349 | 6.8 | 20.9, 1.9, 13.2 W | 1933 MHz | 69, 56 °C | 1915 MHz, 55.9 °C, +0.0 °C | automatic |
| power mode "Best power efficiency" | 19.9 | 34, 58 and 8% | 17.9 (14%), 19.8 (55%) | 344 | 6.8 | 20.3, 1.2, 13.3 W | 1950 MHz | 68, 55 °C | 1950 MHz, 54.9 °C, +0.0 °C | automatic |
| as it is | 19.5 | 34, 64 and 2% | 19.9 (61%) | 351 | 6.8 | 21.1, 2.1, 13.2 W | 1938 MHz | 69, 56 °C | 1950 MHz, 55.9 °C, +0.0 °C | automatic |

| Phase | Minutes | GB/s | ms per round | Levels, and readings within 0.5 GB/s | Readings below 19.5 GB/s | Chip | Graphics unit | TZS1 |
|---|---|---|---|---|---|---|---|---|
| as it is | 0 to 3 | 20.0 | 342 | 19.9 (55%) | 33% | 21.4 W | 1942 MHz | 56 °C |
| as it is | 3 to 6 | 19.6 | 348 | 19.9 (60%) | 34% | 21.0 W | 1938 MHz | 56 °C |
| as it is | 6 to 9 | 19.5 | 349 | 19.9 (59%) | 35% | 21.0 W | 1944 MHz | 56 °C |
| as it is | 9 to 12 | 19.6 | 349 | 19.9 (60%) | 34% | 20.9 W | 1933 MHz | 56 °C |
| power mode "Best power efficiency" | 0 to 3 | 19.6 | 349 | 17.9 (14%), 19.9 (57%) | 34% | 20.3 W | 1950 MHz | 55 °C |
| power mode "Best power efficiency" | 3 to 6 | 19.9 | 343 | 17.9 (13%), 19.9 (56%) | 33% | 20.4 W | 1932 MHz | 55 °C |
| power mode "Best power efficiency" | 6 to 9 | 19.8 | 345 | 17.8 (14%), 19.8 (56%) | 34% | 20.4 W | 1946 MHz | 55 °C |
| power mode "Best power efficiency" | 9 to 12 | 19.9 | 344 | 17.9 (14%), 19.8 (55%) | 34% | 20.3 W | 1950 MHz | 55 °C |
| as it is | 0 to 3 | 19.7 | 346 | 18.0 (16%), 19.9 (59%) | 33% | 21.1 W | 1926 MHz | 55 °C |
| as it is | 3 to 6 | 19.6 | 350 | 19.9 (60%) | 34% | 21.1 W | 1946 MHz | 56 °C |
| as it is | 6 to 9 | 19.5 | 350 | 18.0 (16%), 19.9 (60%) | 35% | 21.0 W | 1937 MHz | 56 °C |
| as it is | 9 to 12 | 19.5 | 351 | 19.9 (61%) | 34% | 21.1 W | 1938 MHz | 56 °C |

| After the switch to | first 10 s | first 30 s | minute 2 |
|---|---|---|---|
| power mode "Best power efficiency" | 19.2 GB/s, 363 ms | 19.4 GB/s, 357 ms | 19.7 GB/s, 346 ms |
| as it is | 20.2 GB/s, 338 ms | 19.9 GB/s, 342 ms | 19.8 GB/s, 344 ms |
