# Heat test `chip-long`, 2026-12-27 07:36 (UTC-0500)

`server-default` wrote without pauses. One RAM stick, lid open, charger connected. A diagnosis: no speed from it is a result. Predictions and limits: `experiments/LEDGER.md`, E108, E110, E116 and E118.

**SHOWN:** the heat of the chip slows the RAM.
- With 11.2 W more, 17.3 instead of 22.7 GB/s, so 23.9% less. In the first 10 s, it was 0.8 GB/s less than before: **SHOWN**
- With 12.0 W more, 16.9 instead of 19.9 GB/s, so 15.3% less. In the first 10 s, it was -0.1 GB/s less than before: **SHOWN**
- **A SECOND STEP:** at least 10% of the readings gather around a level of their own, at least 1.5 GB/s below the usual one. So 20.9 GB/s is no floor, and model A is wrong for so much heat. With the most heat, the levels were 16.8 (90%) GB/s, and 100% of the readings lay below 19.5

Before the phases, it wrote for 230 s. In the last 2 minutes of that, 33% of the readings were slow (at least 30% wanted). Other programs used 2.6% of the processor. A pass of 4 tokens took 176 ms, normal are 175 to 179.

Lenovo's own mode was automatic at the start and automatic at the end.

| Last 3 minutes of | GB/s | Readings below 19.5 GB/s, slow ones, above 22.3 | Levels, and readings within 0.5 GB/s | ms per token | GB per token | Chip, cores, graphics unit | Its clock | TZS0, TZS1 | At the end: its clock, TZS1, change of TZS1 within a minute | Halfway: Lenovo's mode |
|---|---|---|---|---|---|---|---|---|---|---|
| as it is | 24.2 | 1, 64 and 35% | 20.6 (50%) | 229 | 5.5 | 17.2, 2.0, 9.1 W | 1941 MHz | 62, 52 °C | 1950 MHz, 51.9 °C, +0.0 °C | automatic |
| 6 W more | 17.3 | 100, 0 and 0% | 17.1 (59%) | 321 | 5.5 | 27.9, 14.3, 8.0 W | 1929 MHz | 96, 64 °C | 1950 MHz, 64.8 °C, +0.9 °C | automatic |
| without | 21.3 | 2, 91 and 7% | 20.6 (73%) | 259 | 5.5 | 16.3, 1.7, 8.6 W | 1943 MHz | 62, 53 °C | 1950 MHz, 52.8 °C, +0.0 °C | automatic |
| 10 W more | 16.9 | 100, 0 and 0% | 16.8 (90%) | 328 | 5.5 | 28.0, 14.3, 7.9 W | 1906 MHz | 96, 67 °C | 1900 MHz, 66.9 °C, +0.0 °C | automatic |
| without | 18.6 | 66, 34 and 0% | 17.7 (40%), 20.6 (27%) | 299 | 5.5 | 15.6, 1.8, 8.1 W | 1949 MHz | 62, 53 °C | 1950 MHz, 52.9 °C, +0.0 °C | automatic |

What the models say from the measured watts, in GB/s. A and B are from `results/heat/budget.md`. The one with two steps came after a look at the log of E047. Off by: root mean square of all phases but the first, where all of them start from the measured traffic.

| Last 3 minutes of | as it is | 6 W more | without | 10 W more | without | Off by |
|---|---|---|---|---|---|---|
| Measured | 24.2 | 17.3 | 21.3 | 16.9 | 18.6 | |
| Model A | 26.2 | 20.9 | 25.1 | 20.9 | 25.1 | 4.6 |
| Model B | 25.5 | 21.1 | 23.8 | 19.0 | 23.1 | 3.4 |
| two steps | 25.6 | 20.6 | 23.8 | 18.4 | 23.2 | 3.2 |

| Phase | Minutes | GB/s | ms per token | Levels, and readings within 0.5 GB/s | Readings below 19.5 GB/s | Chip | Graphics unit | TZS1 |
|---|---|---|---|---|---|---|---|---|
| as it is | 0 to 3 | 25.1 | 220 | 20.6 (43%) | 1% | 17.4 W | 1948 MHz | 52 °C |
| as it is | 3 to 6 | 24.2 | 229 | 20.6 (50%) | 1% | 17.2 W | 1941 MHz | 52 °C |
| 6 W more | 0 to 3 | 20.4 | 271 | 17.8 (26%), 20.6 (51%) | 30% | 28.3 W | 1926 MHz | 58 °C |
| 6 W more | 3 to 6 | 17.9 | 310 | 17.8 (89%) | 100% | 27.9 W | 1911 MHz | 62 °C |
| 6 W more | 6 to 9 | 17.6 | 314 | 17.8 (70%) | 100% | 27.9 W | 1926 MHz | 64 °C |
| 6 W more | 9 to 10 | 16.9 | 329 | 16.9 (90%) | 100% | 28.0 W | 1934 MHz | 64 °C |
| without | 0 to 3 | 17.0 | 328 | 16.9 (82%) | 100% | 15.7 W | 1948 MHz | 58 °C |
| without | 3 to 6 | 19.8 | 280 | 17.9 (28%), 20.6 (52%) | 33% | 15.9 W | 1948 MHz | 53 °C |
| without | 6 to 8 | 21.5 | 257 | 20.6 (71%) | 1% | 16.3 W | 1940 MHz | 53 °C |
| 10 W more | 0 to 3 | 18.9 | 292 | 17.8 (56%), 20.5 (28%) | 63% | 28.7 W | 1891 MHz | 59 °C |
| 10 W more | 3 to 6 | 17.2 | 321 | 17.0 (61%) | 100% | 28.0 W | 1896 MHz | 64 °C |
| 10 W more | 6 to 9 | 16.9 | 328 | 16.8 (91%) | 100% | 28.0 W | 1904 MHz | 65 °C |
| 10 W more | 9 to 12 | 16.9 | 328 | 16.9 (90%) | 100% | 28.0 W | 1913 MHz | 66 °C |
| 10 W more | 12 to 15 | 16.9 | 328 | 16.8 (90%) | 100% | 28.0 W | 1910 MHz | 66 °C |
| 10 W more | 15 to 18 | 16.9 | 328 | 16.8 (91%) | 100% | 28.0 W | 1908 MHz | 67 °C |
| 10 W more | 18 to 20 | 16.9 | 328 | 16.8 (90%) | 100% | 28.0 W | 1910 MHz | 67 °C |
| without | 0 to 3 | 16.9 | 329 | 16.9 (89%) | 100% | 15.6 W | 1950 MHz | 60 °C |
| without | 3 to 6 | 17.0 | 327 | 16.9 (79%) | 100% | 15.3 W | 1942 MHz | 55 °C |
| without | 6 to 8 | 19.3 | 288 | 17.8 (42%), 20.6 (40%) | 50% | 15.8 W | 1949 MHz | 53 °C |

| After the switch to | first 10 s | first 30 s | minute 2 |
|---|---|---|---|
| 6 W more | 23.4 GB/s, 235 ms | 23.0 GB/s, 239 ms | 20.5 GB/s, 270 ms |
| without | 16.9 GB/s, 330 ms | 16.9 GB/s, 330 ms | 16.9 GB/s, 330 ms |
| 10 W more | 21.4 GB/s, 258 ms | 20.9 GB/s, 264 ms | 18.1 GB/s, 306 ms |
| without | 16.9 GB/s, 327 ms | 16.9 GB/s, 328 ms | 16.9 GB/s, 328 ms |

Heat without the engine: 0 programs 6.1 W and 0.6 GB/s, 2 programs 12.8 W and 0.5 GB/s, 4 programs 21.9 W and 0.6 GB/s, 6 programs 17.4 W and 0.5 GB/s, 8 programs 17.5 W and 0.5 GB/s, 9 programs 30.4 W and 0.6 GB/s, 10 programs 37.5 W and 0.5 GB/s. In the phases: 3 programs for 6 W, 4 programs for 10 W.
