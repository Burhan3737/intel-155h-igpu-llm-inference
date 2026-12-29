# Heat test `graphics-plan`, 2026-12-29 08:56 (UTC-0500)

`server-igpu-dflux` wrote without pauses. One RAM stick, lid open, charger connected. A diagnosis: no speed from it is a result. Predictions and limits: `experiments/LEDGER.md`, E108, E110, E116 and E118.

A phase of 12 minutes shows about 87% (model A) or 64% (model B) of what a change of heat does in the end.

- "Maximum Battery Life": 305 instead of 303 ms per round, so 0.8% longer. Chip 22.2 instead of 22.1 W, graphics unit 1939 instead of 1942 MHz, TZS1 60.0 instead of 59.9 °C
- "Maximum Battery Life" again: 305 instead of 305 ms per round, so 0.0% shorter. Chip 22.1 instead of 22.0 W, graphics unit 1937 instead of 1946 MHz, TZS1 59.9 instead of 59.9 °C
  - **NOISE**, with 0.4% longer rounds on average. Up to 3% could hide in it, which would be 3.4 to 4.7% in the end
- In the first look, the graphics unit ran at 1950 MHz with the setting and at 1892 without it

Before the phases, it wrote for 210 s. In the last 2 minutes of that, 31% of the readings were slow (at least 30% wanted). Other programs used 1.2% of the processor. A pass of 4 tokens took 176 ms, normal are 175 to 179.

Lenovo's own mode was automatic at the start and automatic at the end.

Windows' power setting for the graphics unit was 1 with the charger and 1 on battery (0 is Maximum Battery Life, 1 Balanced, 2 Maximum Performance). Afterwards, both were the same again.

| Last 3 minutes of | GB/s | Readings below 19.5 GB/s, slow ones, above 22.3 | Levels, and readings within 0.5 GB/s | ms per round | GB per round | Chip, cores, graphics unit | Its clock | TZS0, TZS1 | At the end: its clock, TZS1, change of TZS1 within a minute | Halfway: Lenovo's mode |
|---|---|---|---|---|---|---|---|---|---|---|
| as it is | 22.5 | 22, 41 and 36% | 17.9 (11%), 19.9 (34%) | 302 | 6.8 | 22.2, 1.7, 14.4 W | 1941 MHz | 77, 60 °C | 1950 MHz, 59.9 °C, +0.0 °C | automatic |
| "Maximum Battery Life" | 22.3 | 23, 43 and 35% | 17.9 (11%), 19.9 (37%) | 305 | 6.8 | 22.2, 1.6, 14.4 W | 1939 MHz | 77, 60 °C | 1950 MHz, 59.9 °C, +0.0 °C | automatic |
| as it is | 22.3 | 23, 42 and 36% | 17.9 (11%), 19.9 (35%) | 303 | 6.8 | 22.0, 1.5, 14.4 W | 1942 MHz | 77, 60 °C | 1950 MHz, 59.9 °C, +0.0 °C | automatic |
| "Maximum Battery Life" again | 22.3 | 23, 43 and 34% | 17.8 (11%), 19.9 (35%) | 305 | 6.8 | 22.1, 1.6, 14.4 W | 1937 MHz | 77, 60 °C | 1925 MHz, 59.9 °C, +0.0 °C | automatic |
| as it is | 22.1 | 24, 44 and 32% | 17.9 (12%), 19.9 (37%) | 307 | 6.8 | 22.0, 1.5, 14.3 W | 1950 MHz | 77, 60 °C | 1950 MHz, 59.9 °C, +0.0 °C | automatic |

| Phase | Minutes | GB/s | ms per round | Levels, and readings within 0.5 GB/s | Readings below 19.5 GB/s | Chip | Graphics unit | TZS1 |
|---|---|---|---|---|---|---|---|---|
| as it is | 0 to 3 | 23.0 | 295 | 19.9 (29%) | 19% | 22.4 W | 1942 MHz | 60 °C |
| as it is | 3 to 6 | 22.7 | 300 | 17.9 (11%), 20.0 (32%) | 21% | 22.3 W | 1942 MHz | 60 °C |
| as it is | 6 to 9 | 22.5 | 302 | 17.9 (11%), 19.9 (33%) | 22% | 22.3 W | 1935 MHz | 60 °C |
| as it is | 9 to 12 | 22.5 | 302 | 17.9 (11%), 19.9 (34%) | 22% | 22.2 W | 1941 MHz | 60 °C |
| "Maximum Battery Life" | 0 to 3 | 22.4 | 303 | 18.0 (11%), 20.0 (35%) | 22% | 22.2 W | 1942 MHz | 60 °C |
| "Maximum Battery Life" | 3 to 6 | 22.3 | 305 | 18.0 (12%), 20.0 (35%) | 23% | 22.2 W | 1941 MHz | 60 °C |
| "Maximum Battery Life" | 6 to 9 | 22.3 | 305 | 17.9 (11%), 19.9 (36%) | 23% | 22.3 W | 1931 MHz | 60 °C |
| "Maximum Battery Life" | 9 to 12 | 22.3 | 305 | 17.9 (11%), 19.9 (37%) | 23% | 22.2 W | 1939 MHz | 60 °C |
| as it is | 0 to 3 | 22.3 | 305 | 17.8 (11%), 20.0 (35%) | 23% | 22.2 W | 1950 MHz | 60 °C |
| as it is | 3 to 6 | 22.3 | 304 | 17.9 (11%), 19.9 (35%) | 22% | 22.2 W | 1941 MHz | 60 °C |
| as it is | 6 to 9 | 22.3 | 305 | 18.0 (11%), 20.0 (37%) | 21% | 22.1 W | 1946 MHz | 60 °C |
| as it is | 9 to 12 | 22.3 | 303 | 17.9 (11%), 19.9 (35%) | 23% | 22.0 W | 1942 MHz | 60 °C |
| "Maximum Battery Life" again | 0 to 3 | 22.4 | 302 | 18.0 (12%), 19.9 (35%) | 23% | 22.1 W | 1946 MHz | 60 °C |
| "Maximum Battery Life" again | 3 to 6 | 22.4 | 302 | 17.9 (12%), 19.9 (35%) | 22% | 22.1 W | 1923 MHz | 60 °C |
| "Maximum Battery Life" again | 6 to 9 | 22.4 | 303 | 18.0 (12%), 19.9 (35%) | 23% | 22.0 W | 1946 MHz | 60 °C |
| "Maximum Battery Life" again | 9 to 12 | 22.2 | 305 | 17.8 (11%), 19.9 (35%) | 23% | 22.1 W | 1937 MHz | 60 °C |
| as it is | 0 to 3 | 22.3 | 304 | 18.0 (12%), 19.9 (35%) | 24% | 22.1 W | 1944 MHz | 60 °C |
| as it is | 3 to 6 | 22.2 | 305 | 17.8 (12%), 19.9 (37%) | 23% | 21.9 W | 1938 MHz | 60 °C |
| as it is | 6 to 9 | 22.3 | 304 | 18.0 (12%), 19.9 (36%) | 23% | 22.0 W | 1942 MHz | 60 °C |
| as it is | 9 to 12 | 22.1 | 307 | 17.9 (12%), 19.9 (37%) | 24% | 22.0 W | 1950 MHz | 60 °C |

| After the switch to | first 10 s | first 30 s | minute 2 |
|---|---|---|---|
| "Maximum Battery Life" | 22.9 GB/s, 297 ms | 23.0 GB/s, 295 ms | 22.5 GB/s, 303 ms |
| as it is | 21.8 GB/s, 314 ms | 22.2 GB/s, 307 ms | 22.4 GB/s, 303 ms |
| "Maximum Battery Life" again | 22.3 GB/s, 306 ms | 22.0 GB/s, 308 ms | 22.2 GB/s, 304 ms |
| as it is | 22.7 GB/s, 299 ms | 22.9 GB/s, 298 ms | 22.3 GB/s, 303 ms |
