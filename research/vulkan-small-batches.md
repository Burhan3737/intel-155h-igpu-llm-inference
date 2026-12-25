# Why passes of 9 to 32 tokens are slow on the GPU, and how to fix it

**Version of 25 December 2026, after 12:45 (UTC-5).** Research only: nothing was run for this page. The pass times were measured in E020 (Qwen3.5-9B Q4_K_M, build b13683, cool laptop, one RAM stick). **Everything about the fix is calculated, unless a later test is named.**

**What changed:** on 24 December, the usable tokens with 11 guesses were counted with the real engine (E032), and the fix was built (patch 0001, `engines\VERSIONS.md`). **On 25 December, a [new section](#new-9-to-16-tokens-with-all-three-patches-25-december) was added** on passes of 9 to 16 tokens together with patches 0002 and 0003. It corrects the expected costs. Its test has run since then (E104). Later that morning, a part on [what else changes above 8 tokens](#what-else-changes-above-8-tokens) followed, and a second test, for the hot laptop (E109). After 12:45, two more parts were added: [what could make a token above 8 cheaper](#what-could-make-a-token-above-8-cheaper), and [why each token moves about 40 MB](#why-each-token-moves-about-40-mb).

**Measured since (25 December, 12:03 to 12:40; E104, E107, E120 and E121): the costs calculated below for more than 8 tokens are too low.** On the cool laptop, with all three patches, in ms per pass:

| Shape | 8 tokens | 12 | 16 | 16 tokens, as calculated below |
|---|---|---|---|---|
| 2 rows, large groups (confirmed with 8 tokens) | 174 | 211 | 259 | 194 |
| 4 rows, large groups | 176 | 225 | 400 | 186 |
| 2 rows, small groups (four runs) | 183 | 194 | 214 | about 211 |
| **2 rows, small groups, but large ones for matrices of up to 32 rows** (four pairs) | 182 | 192 | **208** | - |
| 4 rows, small groups (one run) | 193 | 220 | 338 | about the same as large groups |

So large groups are only the best choice up to 8 tokens. Above that, small groups with 2 rows are much faster, probably because the inputs of all tokens then still fit into the first cache. 4 rows run into a limit, probably the registers. **What still holds:** the cause of the jump at 9 tokens, and the way around it. Why the calculation failed: [what the measurements changed](#what-the-measurements-changed).

## Answer first

- **Cause:** from 9 tokens on, llama.cpp switches to a different GPU program, made for long prompts. It always computes 32 tokens, even if only 9 are needed, and it keeps only part of this GPU busy. The switch itself is certain. Why the second program is so slow is about 80% sure.
- **Proposed fix:** raise the limit for this switch from 8 to 16 tokens. That is a small change in the C++ code, and the GPU programs stay as they are. No flag, environment variable or newer official build does it.
- **Expected cost after the fix alone:** 12 tokens take about 1.3 times as long as one token (now about 3.5), and 16 tokens about 1.5 times. Together with patches 0002 and 0003, 1.12 and 1.19 times were calculated. **Measured: 1.29 and 1.58 times with the shape that is best for 8 tokens (E104), 1.17 and 1.27 times with the best one for 16 (E120).**
- **Expected gain, with 11 guesses in a row instead of 7:** about +14% on our own code and reasoning prompts, but only about +4% at the median of all 8 code and reasoning prompts (tokens counted, speeds calculated). **Nothing on factual, summary and creative prompts, and so nothing on the median of the 20 prompts.**
- **The limit for going on was missed:** 1.24 times the usable tokens were needed on 4 of the 8 prompts, and only 2 reach it.
- **Branching drafts: the first answer is outdated.** On 24 December, a tree of 7 guesses beat every larger one, even with the fix. That was calculated with the helper DFlash and before patch 0002. With the newer helper DFlux, 15 guesses in branches bring 21% more usable tokens at the median of the 20 prompts (E103, counted, before any cost). **So now it depends on what a token above 8 costs.** That count is indicative only, because its recording missed one of its controls (E049).
- **The Vulkan SDK is not needed.** A build needs about 54 MB of source code in the project folder and changes nothing on the system.

**Recommendation:** do not use the fix for longer drafts in a row. For branches with up to 15 guesses, a token above 8 is still too expensive on the cool laptop, also with small groups. For long texts, E109 decides on the hot laptop. The fix also stays open for several chats at once (row 9): there, it could raise the best total from about 41 to about 65 tok/s, and to about 75 with all three patches and small groups (calculated, the last one from the times of E120).

**Words used here**

- **Pass:** one run of the 9B over one or more tokens. Costs are given as multiples of a one-token pass (168 ms, or 164 ms with patch 0003).
- **Round:** guess some tokens, then check them all in one pass. 7 guesses need a pass of 8 tokens, 11 guesses a pass of 12.
- **Usable tokens:** accepted guesses per round plus the one token that the 9B adds itself.
- **Thread:** one of the 1,024 places in this GPU where work can run at the same time.
- **Group:** the workers that handle some rows of a matrix together. A worker is one of the 8 lanes of a thread.

## New: 9 to 16 tokens with all three patches (25 December)

**The costs in this section were refuted by the tests of the same day,** see the table at the top. They stay as they were written, and [what the measurements changed](#what-the-measurements-changed) explains the difference.

**Written at about 06:05 (UTC-5), before any pass of this size had been timed with them.** Read in the source code and the documentation, and calculated. "All three" means the raised limit (patch 0001), the confirmed shape of patch 0002 (2 rows per group, and larger groups for matrices of up to 12,288 rows), and patch 0003.

- **It should work with up to 16 tokens, without a jump.** A thread then keeps 32 running totals in its 128 registers. 4 rows with 8 tokens need as many, and that ran at nearly full speed (E085: 0.9% slower).
- **Expected: 2.6 ms for each token above 8** (calculated, cool laptop). That is at the low end of what E104 predicts.
- **One other shape is worth a try: 4 rows per group.** It should cost only about 1.5 ms for each token above 8, but its 64 totals are a risk. The same program tests it (E107).
- **For branches with 15 guesses, a token above 8 may cost the pass at most about 1.4 ms,** see [below](#what-this-means-for-branches). On the cool laptop, only 4 rows come close to that.

| Milliseconds per pass, cool laptop | 8 tokens | 10 | 12 | 14 | 16 | Each token above 8 |
|---|---|---|---|---|---|---|
| Prediction of E104, fixed before this page | 174 | 182 | 190 (183-205) | | 207 (195-240) | about 4 (2.5-8) |
| **Confirmed shape, calculated** | **173** | **178** | **183** | **188** | **194** | **2.6** |
| 4 rows, calculated | 175 | | 179 | | 186 (180-215) | 1.5, against 8 tokens with the confirmed shape |
| Default shape, only patches 0001 and 0003, calculated | 190 | | 216 | | 247 | 7 |

These passes score only their last token, as `llama-bench` does.

### What runs

1. **With the raised limit, every matrix step with 9 to 16 tokens uses the few-token programs** ([switch][cpp-9751]). There is one program for each weight format, group size and exact number of tokens. The driver compiles it when it is first needed.
2. **The shape is the same for every number of tokens,** because the switches hold for the whole process. With branches, all passes have the same size, so that costs nothing.
3. **More tokens read nothing more from the RAM.** For every 16 weights, a worker unpacks them once per row. Then it fetches 20 bytes of input for each token from the cache, and adds one product per row.
4. **Rows in the same group share these inputs.** So the more tokens there are, the more an additional row should help.

**Others found the same for up to 8 tokens.** I found no measurement of these programs above 8 tokens on this type of GPU.

| Source | Chip | Rows per group | Result with 8 tokens |
|---|---|---|---|
| [PR #27909][pr-27909], in llama.cpp since August 2026 | AMD Strix Halo | 4 instead of 1 for these formats, from 5 tokens on | Q4_K +31%, Q5_K +20%, Q6_K +0% |
| [PR #32470][pr-32470], open | Intel Arc Pro B60, Windows | 4 instead of 1 for Q4_K and Q5_K, the best of 1, 2, 4 and 8 | Steps 24-33% shorter |
| [PR #35836][pr-35836], open since 25 December | The same, Linux | 2 instead of 1 | +16% |
| E036 | This chip | 2 instead of 1, in larger groups | Whole pass 8.2% shorter |

### Does it fit?

| | Room | 2 rows, 8 tokens: confirmed | 4 rows, 8 tokens: ran, 0.9% slower | **2 rows, 16 tokens** | **4 rows, 16 tokens** |
|---|---|---|---|---|---|
| Registers for running totals | 128 per thread | 16 | 32 | **32** | **64** |
| Registers in all (estimate) | 128 | about 50 | about 75 | **about 65** | **105-110** |
| Shared memory of a group | 48 KB at most, says the driver | 2 KB | 4 KB | **4 KB** | **8 KB** |
| Groups that a core can hold at once, of 32 | 96-128 KB of shared memory per core | 32 | 24-32 | **24-32** | **12-16** |
| Instructions in the main loop (rough count of the source) | 6,000-12,000 | 1,300 | 2,200 | **2,300** | **3,700** |

- **Registers:** [Intel's guide][intel] gives this chip 128 registers of 32 bytes per thread. One running total for 8 workers fills exactly one. A mode with 256 registers exists, but it halves the number of threads. Whether the Windows driver ever uses it for Vulkan, I did not find.
- **Shared memory:** a large group reserves tokens x rows x 128 bytes. Mesa, the Linux driver, [rounds that up][mesa-slm] to a power of two on this generation, so all sizes from 9 to 16 tokens take the same 4 KB with 2 rows. **From 17 tokens on it is 8 KB, so 16 tokens are the natural end for this shape.** Whether the Windows driver rounds as well is not verified. The total per core is 128 KB by Intel's guide, but [a test][cc-mtl] could use only 96.
- **Half as many groups are no loss with 4 rows,** because each of them handles twice as many rows.
- **First cache:** as soon as shared memory is used, [only 64 KB of it are left][cc-mtl]. The inputs of a matrix with 4,096 columns take 4.6 KB per token: 37 KB with 8 tokens, 74 KB with 16. So from 14 tokens on, they do not fit any more. That is a small risk: the widest matrices of the helpers have 111-295 KB of inputs already with 8 tokens, and they gained the most from the larger groups (E084).
- **Program code:** the related Alchemist chips have [96 KB for instructions][cc-bmg], which holds 6,000-12,000 of them.
- **A warning from AMD:** on an RX 7900 XTX, 4 rows were up to 7 times slower with 5 to 7 tokens, but not with 8 ([PR #29679][pr-29679]). So a driver can stumble over single sizes. Every size that gets used needs its own measurement.

### Where the numbers come from

- **The formula:** the matrices without the word table take (130^2.2 + L^2.2)^(1/2.2) ms. 130 ms is the time that the RAM needs, and L the work: 15 ms plus 9.7 ms x tokens / rows. These 9.7 ms are about what it takes to fetch the inputs from the first cache, at 53 bytes per clock and core.
- **It was fitted to measured passes.** With 1 row, it gives 133, 138 and 155 ms for 2, 4 and 8 tokens, and 134.5, 137.6 and 154.5 were measured. For the confirmed shape with 8 tokens, it gives 138 ms, and 139 were measured.
- **Added to that:** the word table (26.5 ms), the small steps (12.6 ms with 8 tokens and 0.5 ms for each further one), minus 3.9 ms from patch 0003.
- **For 4 rows,** the formula alone is too optimistic: with 8 tokens, it expects 5 ms less, but 1.6 ms more were measured. So 6.7 ms were added at every size, and 2 ms more at 16 tokens for the tight registers.
- **What could be wrong:** if computing is the limit and not the fetching, a token above 8 may cost up to about 6 ms.

**Other shapes with 16 tokens,** against the confirmed one:

| Shape | Calculated before the tests | Measured (E107, E120) |
|---|---|---|
| 4 rows, larger groups: `GGML_VK_RM_KQ_INT=4 GGML_VK_MMVQ_LARGE_M=12288` | About 8 ms shorter. Worth a try | 141 ms longer |
| 4 rows, small groups | About the same | 78 ms longer |
| 2 rows, 16 workers per thread, small groups | About 7 ms longer. In larger groups, it was 13.5% slower with 8 tokens (E085) | 212 ms longer |
| **2 rows, small groups** | About 17 ms longer | **47 ms shorter,** and 51 ms with large groups for matrices of up to 32 rows |
| 4 rows with 16 workers per thread, or 8 rows | Impossible: the totals alone would fill all 128 registers | 4 rows: 1,190 ms longer. 8 rows: not tried |

### What the measurements changed

**Added on 25 December 2026, after 12:45 (UTC-5), so after the results of E104, E107, E120 and E121.** The explanation was fitted to the measured times afterwards. It is no prediction.

- **Reading the RAM and working hide each other almost completely.** The formula above lets them add up too early. A sharper one fits: (R^7 + L^7)^(1/7), plus 35.2 ms for the word table and the small steps, and 0.5 ms for each token above 8. R is the time that the RAM needs, L the work. It meets the 14 measured passes that kept within the registers to about 3 ms.
- **With large groups, fetching the inputs is about 1.7 times as expensive.** With 2 rows, the work is 27 ms plus 12 ms per token, against 36 ms plus 8 ms with small groups. The likely reason is the first cache: shared memory leaves only 64 of its 160 KB. What was called a small risk above is the main cost.
- **Small groups lose RAM speed instead.** R is about 147 ms instead of 132, probably because 2,048 rows are read at the same time instead of 512. That is why large groups stay the best choice for up to 8 tokens.
- **Registers:** 2 rows with 16 tokens fit. 4 rows get slower from 12 tokens on, also in small groups, so shared memory is not the reason. The program loads the inputs of one token at a time, so they are hardly the reason either. What grows with the rows are the running totals and the unpacked weights.
- **Not proven.** llama.cpp can print the driver's own figures for each GPU program, perhaps also how many registers did not fit: `GGML_VK_PIPELINE_STATS=_q8_1_f32`. That needs no build and no timing, but it has not been tried. Which figures Intel's driver gives is not known.

### What this means for branches

**By the count E103, everything that a token above 8 costs may take about 2.1 ms with 15 guesses.** The count was repeated on a recording that passes all its controls, with the same result (E117). The pass itself is only part of the 2.1 ms:

| Cost for each token above 8 | Time | Source |
|---|---|---|
| Scoring one more token with the small word table (N10), and handing over its scores | about 0.4 ms | Calculated from E033 and E046 |
| The processor's part of N10 | about 0.3 ms, or 0.1 with patch 0005 | Calculated |
| **Left for the pass itself** | **about 1.4 ms, or 1.6 with patch 0005** | |

- **The processor's part is small, because it only counts for tokens that the server looks at.** Those are the usable ones, not all 16. With 15 guesses, there are about 0.8 more of them per round, at 2.6 ms each.
- **By these calculated times, it would be close.** With the confirmed shape, a token above 8 costs about 3.3 ms in all. Then 15 guesses bring about 10% on the prose prompts, hardly more than 7 guesses in branches (9%). With 4 rows, it is about 2.2 ms and 14%, right at the limit. Both are read from the list of costs in E103. **With the best measured shape, the pass alone costs 4.3 ms for each token above 8, so on the cool laptop 15 guesses do not pay yet** (E120).
- **First expected, but the next point speaks against it: on the warm laptop, the planned long runs hide none of this.** Reading the prompts gives the RAM enough rest there, so all of the extra computing counts. Only in one endless text could 17-26 ms per round hide behind the slower RAM. That is about what 8 more tokens cost the pass at 2.6 ms each ([calculated on 25 December, 06:12](stops.md#a-second-outlook-one-traffic-limit-for-every-setup), for DFlux with patches 0002 and 0003 and with N10).
- **Added after 07:20: the first long runs of E047 speak against the point above.** With DFlash, a round took about 325 ms there, instead of 242 in short answers. It moves about 6.8 GB, which makes 20.9 GB/s, exactly the slow level of the RAM. So with a helper, the RAM may be slow all the time, although prompts are read in between. That is not proven yet. If it holds, a pass waits about 260 ms for its bytes, and most of the extra computing hides behind that. E109 tests it.
- **The longer a round, the more a token above 8 may cost.** The 2.1 ms are for a round of 212 ms. With all three changes, a round of long texts would take about 280 ms at 20.9 GB/s, and the same calculation then allows about 2.8 ms. For 325 ms, it is 3.3 ms. The first limit of E109 was 2.1 ms. It was raised to 2.8 ms for this reason, still before the run.
- **Measured on 25 December (E109): 6.8 ms for each token above 8 on the warm laptop,** or 7.0 converted to the hot one. So even the higher limit was clearly missed. 16 tokens took 299.6 ms, 8 tokens about 245, and the RAM let less through with the small groups: 20.3 instead of 23.7 GB/s. The bytes of a token alone take only about 1.5 ms. **So the order of reading may be part of the price.** Small groups read from 2,048 rows at the same time, the large ones from 512.
- **Measured right after that (E122): on the warm laptop, small groups alone make a pass of 8 tokens 26 ms longer,** against 8 ms on the cool one. The RAM delivers 22.4 instead of 24.7 GB/s, although the chip draws less. An eighth of the 26 ms, 3.3 ms, is in the 7.0 ms above. About 3.7 ms are left for the token itself, still more than the 2.8 ms allowed. So for 16 tokens, a better order is not enough. The program also has to read or compute less for each token. E124 and E126 look at the order itself.
- **More tokens also need more energy, and their heat may slow the RAM further.** In the records of E036, a pass of 1 token needed about 3.2 J of the chip, and one of 8 tokens about 4.3 J with the confirmed shape. That makes about 0.16 J for each further token (few readings, see [round-anatomy.md](round-anatomy.md), section 6). If it goes on like this, 8 more tokens need about 1.3 J per pass, or 4-5 W in long texts (calculated). Such heat acts only after minutes, so E109 measures in long blocks.

**Before whole answers are written with more than 8 tokens per pass,** the check of the results has to be repeated: E038 looks at the real matrix sizes with 8 tokens only.

**An idea for a later build, which needs a decision of its own:** a large group reserves 32 places in shared memory for each running total, but only 4 of them are used, one per thread. With 4 places, it would need 8 times less.

**Warming up:** after every start, the engine needs about 0.67 s to prepare its programs for a new number of tokens. **The very first time takes longer,** because then the driver has to compile them: in the record of E085, 8-16 s for each new shape with 8 tokens. So the first run of E104 takes about 2 minutes more (calculated). `llama-bench` runs one pass of each size before it measures it, so none of this gets into the times.

### What could make a token above 8 cheaper

**Added on 25 December 2026, after 12:45 (UTC-5). These are designs only,** read in the source code and calculated with the formula that was fitted to the tests above. Nothing was compiled or tried, and any build needs a decision of its own.

| Change | 16 tokens, cool laptop | Each token above 8 | Size |
|---|---|---|---|
| **Two shapes in one process:** large groups for up to 8 tokens, small ones above. Patch 0013 in `engines\patches\branches\` | 208 ms, and 174 ms for 8 tokens. Both were measured, but in separate programs | 4.3 ms | Written, about 20 lines. The other two need it as well |
| **Larger steps:** a worker takes 32 weights at a time instead of 16, so it fetches the scales half as often | 190-193 ms (186-201) | 2-3 ms | About 30 lines, nearly all in the GPU program |
| **Shared inputs:** every worker takes a row of its own, and the 8 workers of a thread hand their inputs to each other | 174-182 ms | 0-1.5 ms | About 75 lines, a new path in the GPU program |

- **In short answers, the pass may cost about 1.4 ms for each token above 8** (see above). Only the shared inputs could get there.
- **In long texts, these changes help less.** On the hot laptop, the measured bytes of a token alone take about 2 ms. The order in which the rows are read probably counts more there than the work.
- **Larger steps would also help with 8 tokens:** about 5-6 ms less per pass on the cool laptop, but hardly anything on the hot one, where the RAM sets the pace. They need four more registers per row.
- **Shared inputs are the larger risk.** Handing them around takes about 40% more instructions. Whether this driver offers the function for it (`subgroupBroadcast`) was not checked. And 8 threads have to split each row, so the group needs 4 KB of shared memory again.
- **Both change the order of the sums or the rounding,** so the check of the results (E038) has to run again.
- **Not worth it:** two halves of 8 tokens inside one pass. The weights would be read and unpacked twice, which makes about 211 ms. Going through the inputs token by token is what the program already does.

### What else changes above 8 tokens

**Added on 25 December 2026, after 07:20 (UTC-5).** Read in the source code of b13683 and calculated for Qwen3.5-9B. Nothing was run.

**No other step jumps the way the matrix steps did. But attention changes its path at 9 tokens, and branches make the small convolutions more expensive.**

| Part of a pass | What happens with more than 8 tokens | What 16 tokens cost more than 8 |
|---|---|---|
| Running states of the 24 delta-net layers | **Nothing doubles, neither at 9 nor at 17 tokens.** One step goes through all tokens. It reads each state once and writes it once | Only a little computing |
| Attention in the other 8 layers | **From 9 tokens on, it reads its memory twice as often, from 17 on three times.** See below | At most 6.3 ms for every 1,000 tokens of text, at 20.9 GB/s. Probably far less. Nothing in an empty text |
| Inputs kept in case a guess was wrong | They grow evenly, from about 13.5 to 24.5 MB, and every pass copies all of them. The server has to start with 15 guesses as its maximum | About 40 MB of traffic |
| Small convolutions, only with branches | Each token needs a window of its own, 4 tokens long. That makes 64 columns instead of 19 | About 1.1 ms more than the 1.1 ms that [branching-drafts.md](branching-drafts.md) counts for 8 tokens. So branches with 15 places cost about 6-7 instead of 5 ms per round, and a token above 8 may cost about 0.2 ms less |
| All of it, in bytes | Calculated: about 37 MB for each token, of which probably about 20 MB reach the RAM ([round-anatomy.md](round-anatomy.md), section 9). **Measured since: about 40 MB,** see [below](#why-each-token-moves-about-40-mb) | Calculated: 0.9-1.0 ms for each token at 20.9 GB/s. **With 40 MB: 1.9 ms** |

- **So more tokens are not free, even if the RAM alone is the limit.** As first calculated, the last line of the table makes about 7-8 ms for 8 more tokens. With the measured bytes, it is about 15 ms. The first prediction of E109 was 6 ms.
- **Attention up to 8 tokens:** 16 query heads share 4 parts of the attention memory. The four heads of a part work together, and two tokens share a group of workers. That makes 4 groups for each part, and each of them reads the whole part.
- **Attention from 9 tokens on:** that cooperation is switched off. Every head works alone, in blocks of 8 tokens. That makes 8 groups for each part with 9 to 16 tokens, and 12 with 17 to 24. A block is always computed in full, so 9 tokens cost as much as 16. The groups start together, and the cache of 4 MB probably serves most of these reads. That is not verified.
- **E104 and E109 cannot show this part,** because `llama-bench` starts every pass with an empty text. With `-d 1000`, it would read 1,000 tokens once and restore that state before every pass, outside the timed part. 8 and 16 tokens would take about 25 s together (calculated).
- **Trees should always have the same number of places,** because the engine records its GPU commands and reuses them only as long as nothing in the pass changes its size.

### Why each token moves about 40 MB

**Added on 25 December 2026, after 12:45 (UTC-5).** Two short trials with the counters of the RAM showed 5.80 GB for a pass of 8 tokens and 6.12 GB for one of 16. That makes 40 MB for each token above 8. Everything else here is read in the source code or calculated.

- **Part of it may not come from the tokens.** The counters also see the screen and Windows, and the pass of 16 tokens took 85 ms longer. So each GB/s of such traffic adds about 11 MB per token. By the source code, a token moves at most about 26 MB in `llama-bench`, or about 31 MB if inputs of the matrices are fetched from the RAM a second time.
- **The cache can hardly help.** Between the step that writes a result and the step that reads it, a matrix of 10-40 MB usually passes through the 4 MB that all cores of the GPU share.
- **No setting was found that changes this.** `llama-bench` already plans the places of the results for exactly the tokens of a pass. `llama-server` plans for 512 tokens, but uses the places in the same order. A smaller `-ub` would probably save 0-10% of these bytes, and prompts would be read more slowly.
- **The largest results are the three with 12,288 values in each feed-forward block,** 48 KiB each. Each of them is written once and read once. That makes 9.4 MB per token in all 32 layers, about a third of the 26 MB.

Two small changes to the engine could save half of these 9.4 MB. Neither has been written or tried:

| Change | Saves per token | 16 tokens, hot laptop | What it takes | What could go wrong |
|---|---|---|---|---|
| Multiply the two halves of the block inside the second matrix step | 3.1 MB | At most 2.4 ms | One condition in the engine's code generator (`ggml-vulkan-codegen.cpp`, line 1549) and a build | The two matrix steps no longer overlap. A remark in the source says that this costs more than it saves, so the engine avoids it on purpose. Here, it may cost about 0.5 ms per pass with large groups and up to 2 ms with small ones (estimate). Then nearly nothing is left of the gain with 16 tokens |
| Hand on one half in 16 instead of 32 bits | 1.6 MB | At most 1.2 ms | About 5 lines in `llama.dll` and a build | The rounding changes slightly, so the results have to be checked again |

**Neither decides about branches:** together, they save at most about 0.2 ms for each token.

## 1. Why it is slow

| Tokens in the pass | GPU program | What it does | GPU threads it can fill (calculated) | Measured |
|---|---|---|---|---|
| 1 | Matrix times vector, decimal numbers | Reads the weights once | All 1,024 | 168 ms |
| 2-8 | Matrix times vector, whole numbers | Reads and unpacks the weights once and uses them for every token | All 1,024 | 171-193 ms |
| 9-32 | Matrix times matrix, small tile | Always computes 32 tokens: 72% wasted at 9, 50% at 16 | 128-512 | 574-623 ms |
| 33 and more | Matrix times matrix, medium tile | Computes 64 tokens at a time | 256-1,024 | 483 ms at 33 |

**What supports this**

- **Source code of b13683:** the limit is a fixed number, [`mul_mat_vec_max_cols = 8`][types-456]. [`ggml_vk_use_mul_mat_vec`][cpp-9751] checks it, and the [tile choice][cpp-3921] switches from 32 to 64 above 32 tokens. Our measured steps are at exactly these places.
- **Moving the limit moves the jump.** Someone tested limits of 4, 8 and 16 on an Intel Arc Pro B70, and the jump followed each time ([PR #27652][pr-27652]).
- **Avoiding the second program helps on this very chip.** The author of [yoga-ai][yoga] runs a 155H under Linux and sends 9 to 64 tokens through the first program in pieces of 8. Pieces of 16 prompt tokens were then read three times as fast: 69-73 instead of 23 tok/s, with Qwen4-35B-A3B ([patch 0004][yoga-0004]).
- **Too few threads:** on the same chip, also under Linux, a different GPU program ran 1.5 times as fast with 512 instead of 256 workers per group ([issue #34152][i-34152]). Its author calls the GPU "latency-bound". Our small tile uses groups of 32 workers.
- **RAM is not the difference:** all these programs read the weights once per pass.
- **Ruled out:** the special layers of Qwen3.5 (Gated DeltaNet) do not change their program at 9 tokens on this GPU.

**Other GPUs:** AMD cards show the same jump ([#34078][i-34078], open; [#25356][i-25356], closed as inactive). NVIDIA cards do not.

## 2. Possible fixes, by effort

Cost of a pass compared with one token. **Longer drafts pay off only if 12 tokens cost at most about 1.45, or 16 tokens at most 1.5-1.65** (calculated in section 3).

| Fix | Effort | 12 | 16 | 24 | 32 | Effect on writing speed |
|---|---|---|---|---|---|---|
| None (today) | | 3.5 | **3.53 measured** | 3.6 | **3.70 measured** | 7 guesses are the maximum |
| Flag or environment variable | None exists | | | | | |
| Newer official build | None helps: the limit is still 8 in the main branch, and b13689 was the newest release when I looked | 3.5 | 3.5 | 3.6 | 3.7 | None |
| Smaller batches (`-ub 8`) | Flag | 2.2 | 2.3 | 3.4 | 4.6 | None. Prompts would be read at about half the speed |
| Medium tile from 9 tokens on | Small patch | 2.6 | 2.7 | 2.8 | 2.9 | None |
| Chunks of 8 tokens inside the GPU code ([yoga-ai, patch 0004][yoga-0004]) | Medium, needs porting | 2.2 | 2.3 | 3.4 | 4.6 | None for drafting. A safe fallback for short pieces of a prompt |
| **Limit raised to 16 or 32** | **Small patch** | **1.3** (1.26-1.7) | **1.5** (1.4-2.3) | **1.9** (1.6-3.4) | **2.4** (1.8-4.6) | **Section 3** |
| **The same with patches 0002 and 0003** | **Built** | 1.12 calculated. **Measured: 1.29 with large groups (E104), 1.17 with the best shape (E120)** | 1.19 calculated. **Measured: 1.58 with large groups (E104), 1.27 with the best shape (E120)** | 1.4, calculated | 1.6, calculated | [New section](#new-9-to-16-tokens-with-all-three-patches-25-december). Above 16 tokens, the risks grow |
| Narrow tiles for GPUs without matrix units | Large patch, new GPU code | 1.3-2.0 | 1.3-2.0 | 1.6-2.5 | 1.6-2.5 | Rough guess; not better than the line above |

### Where the estimate for the proposed fix comes from

This is about the raised limit alone. With patches 0002 and 0003, [another calculation](#where-the-numbers-come-from) applies, which also fits the tests of 25 December.

- **Low end:** the measured increase from 4 to 8 tokens (4.6 ms per token) simply continues.
- **High end:** from 8 tokens on, the time grows in proportion to the tokens.
- **Middle:** in published tests, an Intel B70 and an AMD RX 7900 XT both reach about 11% of their theoretical speed in this program. On our GPU, that would be about 10 ms per token. I combined this with the time for reading the weights and fitted it to our measured passes of 4 and 8 tokens.
- **Cross-check:** the B70's own ratios would give 1.46 at 12 tokens and 1.81 at 16. That is probably too pessimistic, because the B70 has about 2.5 times less computing power for each byte per second of memory speed.

### Measured by others with the limit at 16

| GPU, model | 9 tokens | 12 tokens | 16 tokens |
|---|---|---|---|
| Intel Arc Pro B70, Mistral-Small-24B, Windows ([PR #27652][pr-27652]) | 19.7 → 131.5 tok/s | 29.4 → 147.4 | 45.4 → 158.5 |
| AMD RX 7900 XT ([#34078][i-34078]) | 513 → 747 tok/s | 657 → 784 | 826 → 781 |

The B70 is a newer Intel generation with matrix units, so its factors do not carry over to our laptop.

### The main risk

Every worker keeps a running total for each token. If these totals no longer fit into its registers (its fastest memory), the speed collapses. That happened on an Intel Arc A770 in 2024, above 6 tokens, with an older version of this program ([PR #10991][pr-10991]). Today's version needs less room: 16 totals for most of our weights and 32 for the 8-bit ones, with space for 128 values. I judge the risk as moderate to low at 16 tokens and higher at 32.

**Update, 25 December:** with the confirmed shape of patch 0002, all formats need 32 totals at 16 tokens. That many already ran without trouble, in 4 rows with 8 tokens (E085). So the risk at 16 tokens looks low, and at 32 tokens, with 64 totals, it stays higher.

### The patch (sketch)

**The finished file is `engines\patches\0001-vulkan-mmv-max-cols.patch`,** built by `engines\patches\build.cmd` together with two others (`research\round-anatomy.md`). That worked on 24 December at 14:34. Passes of up to 16 tokens have been timed with this DLL since then (E036, E037, E104, E107, E120, E121). Whether its results are right is checked separately (E038).

```cpp
// ggml-vulkan-types.h, line 456: size of the program tables (was 8)
static constexpr uint32_t mul_mat_vec_max_cols = 32;

// ggml-vulkan.cpp, line 1888
static uint32_t ggml_vk_mul_mat_vec_max_cols(const vk_device & device) {
    if (device->coopmat2 && !device->disable_narrow_mul_mat) return 4u;
    static const uint32_t limit = [] {
        const char * s = getenv("GGML_VK_MMV_MAX_COLS");
        return (uint32_t) std::clamp(s ? atoi(s) : 8, 1, (int) mul_mat_vec_max_cols);
    }();
    return limit;
}

// ggml-vulkan.cpp, lines 9427 and 9822: compare with the number 8 instead of
// mul_mat_vec_max_cols, so that two other code paths keep their behaviour
```

One DLL then serves as both control (8) and variant (16 or 32), so both come from the same compiler. The idea and the variable's name come from [PR #27652][pr-27652] and its author's [vulkancliff][cliff] project (MIT licence): credit them.

## 3. What it means per prompt type

Speed compared with writing without drafting, on the cool laptop. **All values are calculated.** Only the factual prompt with 7 guesses has a measured speed (1.89x).

| Our own prompts | Today, 7 guesses | 11 guesses with the fix | 15 guesses with the fix |
|---|---|---|---|
| Code | 3.7x | **4.2x (+14%)** | 3.9x (+4%) |
| Reasoning | 4.2x | **4.7x (+14%)** | 4.7x (+12%) |
| Factual | 1.9x | 1.8x (-8%) | 1.5x (-20%) |
| Summary | 1.8x | 1.7x (-8%) | 1.5x (-20%) |
| Creative | 1.4x | 1.2x (-12%) | 1.05x (-23%) |

- **What is counted:** the usable tokens for code and reasoning with 11 guesses (E032). The speeds assume that 12 tokens cost 1.3 times as much as one, and that 11 guesses cost the helper 4 ms more than 7.
- **If 12 tokens cost more than about 1.5,** nothing is left of the gain, even on our own code prompt.
- **On the hot laptop:** about 2 percentage points more with 11 guesses.
- **Drawn prompts, counted (E032):** 1.23, 1.16 and 1.17 times the usable tokens on code, 0.95, 1.17 and 0.98 times on reasoning. The two values below 1 compare different texts, because these answers changed after 18 and 50 tokens. The median of all 8 is 1.17 times, about +4% speed (calculated).
- **One setting applies to all prompts.** This build ignores changes to the number of guesses per request. With 11 guesses for everything, the median would fall by about 8%. A confidence limit (`--spec-draft-p-min`) could cut that loss to about 2% at best; this is untested.

**Usable tokens per round behind this table**

| Guesses | Code | Reasoning | Factual | Summary | Creative | Source |
|---|---|---|---|---|---|---|
| 7 | 5.52 | 6.20 | 2.85 | 2.73 | 2.04 | Counted |
| **11** | **7.08** | **7.97** | | | | **Counted with the real engine (E032)** |
| 11, estimate before E032 | 7.0 (6.7-7.2) | 8.0 (7.6-8.2) | 2.96 | 2.84 | 2.04 | Calculated from the log |
| 15 | 7.5 (7.1-7.7) | 9.1 (8.4-9.4) | 2.97 | 2.84 | 2.04 | Calculated from the log |

- **Method:** if all 7 guesses of a logged round were right, I joined it with the next round, as if one longer draft had covered both. The middle value assumes that the 8th guess is right in 90% of cases, the range 70-100%. E032 confirmed the middle values within about 1%, so those for 15 guesses are probably close as well. A second estimate from the same log had been lower (6.7 and 7.7).
- **`results\feasibility.md` is too optimistic for code:** it guesses 8.51 usable tokens with 15 guesses. The log supports at most 7.7.

## 4. Branching drafts for ordinary text

**Outdated since 25 December:** this section was calculated with DFlash and with the raised limit alone. The newer count with DFlux is E103 in the ledger, the newer costs are in the [new section](#new-9-to-16-tokens-with-all-three-patches-25-december).

A branching draft also checks second choices, for example two candidates for the first token. I counted this from the same logged rounds, choosing the places by the draft's own odds.

| Guesses in the tree | Pass | Usable tokens: factual / summary / creative | Speed against today (calculated) |
|---|---|---|---|
| 7 | 8 tokens, **works today** | 3.08 / 3.04 / 2.33 | **+8 / +11 / +14%** |
| 11 | 12 tokens, with the fix | 3.27 / 3.31 / 2.47 | +3 / +9 / +9% |
| 15 | 16 tokens, with the fix | 3.34 / 3.44 / 2.51 | -7 / 0 / -2% |
| 31 | 32 tokens, with the fix | 3.51 / 3.67 / 2.62 | -38 / -32 / -35% |

**So by this older calculation, larger passes do not help ordinary text.** The tree of 7 guesses (idea N4) is the better lead. It is still a large patch of its own, and this table leaves out any extra cost of the branches. The log holds only the three best candidates per place and 7 places in depth.

## 5. What a build needs

**Already on this laptop:** the Microsoft compiler (MSVC 14.44) with `vcvars64.bat`, Windows SDK 10.0.26100, CMake 3.31.6, Ninja and Python.

**Can parts of the official build be reused? Yes, nearly everything.**

- Only `ggml-vulkan.dll` has to be rebuilt. The other official files stay, in a **copy** of the engine folder.
- The GPU programs are stored as text inside the DLL and compiled while it runs. The build therefore does not need `glslc`, the shader compiler from the Vulkan SDK.
- The official DLL uses only four functions of `vulkan-1.dll`, which Windows already has. A text file with these four names is enough to create the missing import library.

### Option A, recommended: no SDK

| Package | Download | Source |
|---|---|---|
| llama.cpp source, tag b13683 | 41.8 MB | `https://codeload.github.com/ggml-org/llama.cpp/tar.gz/refs/tags/b13683` |
| Vulkan header files 1.4.357 (Khronos) | 3.4 MB | `https://codeload.github.com/KhronosGroup/Vulkan-Headers/tar.gz/e3b1eec08173d6b825cd3ac88c885a63b621504a`, SHA-256 `f492279345cbc10708b64fcd432b3ff6c8246a5837c4db2b649abba00cf82208` |
| Shaderc, glslang, SPIRV-Tools, SPIRV-Headers | 9.0 MB together | Fetched by llama.cpp's build script, which checks their hashes. The four files offered today match |

- **Folder:** `engines\src\` and a new engine folder, both inside the project.
- **Changes on the system:** none. No installation, no administrator rights, no registry, no PATH.
- **Decision:** as I read the project rules, this is not a system-wide install. The build was approved on 24 December for patches 0001-0003 and finished at 14:34.

**Steps, in a shell opened with `vcvars64.bat`:**

1. Set `TEMP` and `TMP` to a folder inside the project.
2. Write `vulkan-1.def` with the line `LIBRARY vulkan-1.dll`, the line `EXPORTS`, and the four names `vkGetInstanceProcAddr`, `vkGetDeviceProcAddr`, `vkGetPhysicalDeviceFeatures2` and `vkCmdCopyBuffer`. Then run `lib /def:vulkan-1.def /machine:x64 /out:vulkan-1.lib`.
3. Apply the patch and run:
   ```
   cmake -S <source> -B <build> -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_VULKAN=ON -DGGML_NATIVE=OFF -DGGML_CPU=OFF -DGGML_BACKEND_DL=ON -DVulkan_INCLUDE_DIR=<headers>\include -DVulkan_LIBRARY=<folder>\vulkan-1.lib
   cmake --build <build> --target ggml-vulkan
   ```
4. Copy the official engine folder and replace `ggml-vulkan.dll` in the copy.

**The build uses all processor cores, so never run it beside a benchmark.** On 24 December, `build.cmd` kept it to the 8 efficiency cores, and it took 6.6 minutes.

### Option B, only if A fails: the Vulkan SDK as a plain folder

Exactly this would have to be decided:

- **What:** the Vulkan SDK 1.4.357.0 from LunarG, `https://sdk.lunarg.com/sdk/download/1.4.357.0/windows/vulkansdk-windows-X64-1.4.357.0.exe`. It is an installer that has to be run once.
- **Size:** 288 MB to download, roughly 1 GB on disk (estimate). SHA-256 published by LunarG: `81f474711e9042f4cd22b31b2f7a8870db2e428b21586fb43dd80150be97310d`.
- **Folder:** `engines\vulkan-sdk-1.4.357.0\` in the project.
- **Command:** `<installer> --root <folder> --accept-licenses --default-answer --confirm-command install copy_only=1`
- **Changes on the system:** none, according to [LunarG's guide for this version][sdk-guide]. With `copy_only=1`, the installer only copies files: no registry entries, driver layers, shortcuts or PATH changes. **Without it, the installer changes the registry, PATH and system variables.**
- **Administrator rights:** probably not needed. LunarG said so for version 1.3.296, but that page is no longer online, and the guide for this version does not mention it. If Windows asks for them, stop.

## 6. The test

**New on 25 December: passes of 8 to 16 tokens with all three patches,** on the cool laptop (E104 and E107) and on the hot one (E109).

```
python -B engines\patches\many_tokens.py
python -B engines\patches\many_tokens.py hot
python -B engines\patches\passes.py stop
```

- **Both first check the memory** like the harness. They need a quiet laptop, an open lid and the charger. The third command ends them within seconds.
- **The first one times single passes in four rounds.** Each round has three short programs: the confirmed shape with 8, 12 and 16 tokens, 4 rows with the same sizes, and the confirmed shape with 1, 4, 8, 10 and 14 tokens. From round to round, the order turns around. The passes of 4 tokens only give the harness a normal value (`results\own-builds\plan.md`). About 7 minutes, plus cooling, and about 2 more the first time.
- **`hot` is one long program of about 45 minutes,** with the confirmed shape and only about a second between its blocks. Every block has 2,400 passes of one size, which takes about 10 minutes. After a block of 8 tokens as a warm-up come three that count, with 8, 16 and 8 tokens. Judged are the last 3 minutes, the block of 16 tokens against the mean of the two beside it.
- **The start of each block shows the cost without the additional heat.** Seconds 5 to 25 are compared with the end of the block before, whose heat the laptop still has. If start and end differ by more than 0.5 ms for each token above 8, the verdict says so.
- **Long blocks, because the RAM follows the heat slowly.** The first plan had five blocks of 4.4 minutes. By the models A and B in `results\heat\budget.md`, they would have shown only 53 or 21% of what heat does. The new ones show about 90 or 58% (simulated), but give only one comparison.
- **So the program also calculates the cost in the end.** The time for the bytes that a token moves is there at once and does not grow. The rest is taken for an effect of heat, of which the blocks show only a part.
- **There are three verdicts.** *Passed*, if a token above 8 would cost at most 2.1 ms even in the end, by both models. *Not passed*, if it costs more than that at the end of the blocks. *Open* in between: then E108 has to tell which model is closer.
- **The calculations of both tests have a test of their own:** `python -B engines\patches\test_many_tokens.py`, a few seconds with made-up passes, no engine.
- **Both also read the watts** of the chip and its graphics unit, and work out the energy of a pass for each shape and number of tokens. In long texts, heat probably slows the RAM down, so a shape that needs less energy may be worth more there than one that is a little faster. In the records of E085, 4 rows needed about 7% less energy than 2 rows with 8 tokens, although they took 0.9% longer. Only two short runs show that ([round-anatomy.md](round-anatomy.md), section 6). The first test takes 8-12 readings of about a second for each case. Differences below about 4% will hardly show in them (estimate).
- **Predictions and limits** are in the ledger. The most important number is the time for each token above 8. For the energy, no limit was fixed.
- **The first one has run** (E104 and E107, 25 December, from 12:03 on). The one for the hot laptop, `hot`, never ran. `python -B engines\patches\hot_shapes.py both` took its place on 25 December, with small groups for the 16 tokens and a limit of 2.8 ms (E109, not passed).

**The older test (E039),** for the raised limit alone, follows here unchanged. `python -B engines\patches\passes.py limit` runs its step 2.

**Step 0: count first, about 10 minutes, any time no benchmark runs.** No build and no timing.

- **Run:** the official build with the settings of `server-igpu-dflash`, on the 8 code and reasoning prompts of the tuning set, once with 7 and once with 11 guesses (`--spec-draft-n-max`). If time allows, also with 15.
- **Prediction:** 1.28 times the usable tokens on our own code prompt and 1.29 times on our own reasoning prompt; by the other count 1.21 and 1.24 times. On the drawn prompts 1.15-1.2 times.
- **Limit for going on:** at least 1.24 times on at least 4 of the 8 prompts. That equals 10% more speed if 12 tokens cost 1.3. **I expect this to be missed** (about 30% chance of passing). Row 9 would then be the only reason to build.
- **Result (E032, 24 December, 11:51-11:56): missed.** Reached on 2 of 8 prompts: our own code (1.28 times) and our own reasoning (1.29). The median is 1.17 times.

**Steps 1-3: the fix itself, about 12 minutes without cooling breaks.** The usual start conditions apply: lid open, on AC power, both temperatures reached, `engines\IN-USE.txt` held. Copy the predictions into the ledger first.

1. **Check the explanation (2 minutes, official DLL).** Set `GGML_VK_PERF_LOGGER=1` and run `llama-bench -p 8,9,33 -n 0 -r 3`. Expected: nearly all of the extra 380 ms at 9 tokens is in the `MUL_MAT` lines. If not, my explanation is wrong: stop. **Done at 09:13 (E031): confirmed,** 399 of 402 ms.
2. **Measure (6 minutes).** Patched DLL with `GGML_VK_MMV_MAX_COLS` at 8, 16, 32, 32, 16 and 8, in this order, so that warming up affects all three alike:
   `llama-bench -m models\gguf\Qwen3.5-9B-Q4_K_M.gguf -dev Vulkan0 -ngl 99 -p 1,8,9,12,16,24,32,33 -n 0 -r 8`
   Then run the official DLL once with the same command.
3. **Check the answers (3 minutes).** `llama-perplexity` on one local text that is not a held-out prompt, 4 chunks of 512 tokens: limit 8 with `-b 8 -ub 8`, then limit 16 with `-b 16 -ub 16`.

**Prediction, compared with one token in the same run**

| Tokens | 9 | 12 | 16 | 24 (limit 32) | 32 (limit 32) |
|---|---|---|---|---|---|
| Control, limit 8 | 3.4 | 3.5 | 3.5 | 3.6 | 3.7 |
| With the fix | 1.2 | 1.3 (1.26-1.7) | 1.5 (1.4-2.3) | 1.9 (1.6-3.4) | 2.4 (1.8-4.6) |

**The test is valid only if** the control stays within 3% of the official DLL for 1 and 8 tokens and within 5% for 33 tokens, and the two perplexity values differ by at most 0.5%. On the B70 the difference was 0.03%.

| 12 tokens cost | Verdict |
|---|---|
| Up to 1.3 | **Passed.** Test 11 guesses on all prompt types |
| 1.3 to 1.45 | Less than 10% gain. Not worth a changed build for drafting |
| 1.45 to 2.2 | No use for drafting. Look at 16 tokens for row 9 |
| Above 2.2 | **Failed,** probably because of the registers. Fallback: chunks of 8 |

**Before any published number:** also run llama.cpp's own test program, `test-backend-ops`. The official package does not include it, but it was built together with our DLL: `python -B engines\patches\passes.py check` (E038).

## 7. Other benefits

- **Several chats at once (row 9):** 16 chats would write about 65 tok/s in total (41-70) instead of 27. Today's best is about 41 with 8 chats. Calculated from pass times only: separate chats cost extra, which is not included. **With all three patches and small groups, the same calculation gives about 75,** from the times of E120 (25 December).
- **Drafting in two or more chats at once** also needs passes of more than 8 tokens (two chats with 7 guesses each make 16), so it probably runs into the same jump today.
- **Short pieces of a prompt** (9-32 tokens) would be read in about 0.2-0.4 s instead of 0.6 s.

## 8. Is it worth reporting to the llama.cpp developers?

**Yes, but only with our own measurements.** Among llama.cpp's issues I found no report of this jump for this GPU type, and no open pull request that fixes it there. The only fix I know of for this chip is yoga-ai's patch, outside llama.cpp. In [PR #27652][pr-27652], a maintainer asked for a setting per GPU type instead of an environment variable, and numbers from this chip would support one. [PR #35529][pr-35529] would give this GPU type its own name in the code, which makes such a setting easy.

- **Where:** a comment on [#34078][i-34078] with the table from step 2.
- **Rules of the project ([AGENTS.md][agents]):** AI help is allowed, but whoever submits a report is responsible for the content, and text written by an AI must say so. So it should be written in one's own words.
- **It is a publication,** so it needs its own decision.

## 9. Side findings

- **Ideas P2 and P7 probably do not need the SDK either,** because this build compiles its GPU programs at run time. The open question about the SDK (H6) may no longer matter. By reading only, not tried.
- **OpenVINO (row 27) does not use these GPU programs.** Measure its passes of 1, 8, 9, 12, 16, 32 and 33 tokens too. If it has no jump, longer drafts can be tested there without a patch.
- **Drafting on a 155H with llama.cpp has been published:** [yoga-ai][yoga] reports 16-25% more speed with one MTP guess on Qwen4-35B-A3B (Linux, faster RAM). Our wording about DFlash still holds, but never say that drafting in general is unpublished for this chip.
- **Waiting between GPU steps:** the same author measured about 16 µs per wait and 1,400 waits per token on that model, 23 of 60 ms. We have 394 per one-token pass, and they cost almost nothing here (`research\round-anatomy.md`).
- **MiniCPM5 and Qwen4 (rows 13 and 14):** their expert layers already avoid the jump up to 32 or 64 tokens, depending on the model. Their other layers do not.

## 10. Not verified

- What a pass of 16 tokens costs on the hot laptop (E109). On the cool one, passes of up to 16 tokens have been timed.
- That the DLL with the patches gives the same results as the official one (E038 will show it). Without its switches, it is as fast as the official one: within 1.1% in E036.
- Why 4 rows get so slow from 12 tokens on. The times speak for too few registers, but no figure from the driver confirms it.
- What attention costs with more than 8 tokens in a longer text. No planned test shows it.
- How much of the measured 40 MB for each token belongs to the token itself, and how much to the screen and Windows.
- That each token above 8 needs as much energy as those before it, and how fast the RAM follows the heat of the chip.
- That the Windows driver runs this program with 8 workers per thread, as assumed. The tests speak for it: with 16 set by hand, the times changed (E036).
- `-ub 8` together with DFlash, and how well a confidence limit works.

## Sources

- **Source code (b13683):** [limit][types-456], [per-GPU function][cpp-1888], [switch][cpp-9751], [tile choice][cpp-3921], [worker groups on Intel][cpp-7303]. For the new section also the programs themselves, `mul_mat_vecq.comp`, `mul_mat_vecq_funcs.glsl` and `mul_mat_vec_base.glsl`, and the lines that create them (`ggml-vulkan.cpp`, 3937-4122). For what else changes above 8 tokens: `gated_delta_net.comp` and `ggml-vulkan.cpp`, 11280-11800 (attention), 14236-14386 (states) and 18626-18773 (reuse of recorded commands)
- **Upstream:** [#34078][i-34078], [#25356][i-25356], [#34152][i-34152], [PR #27652][pr-27652], [PR #10991][pr-10991] (origin of the limit), [PR #34507][pr-34507] (narrow tiles, AMD only: 36-41% faster at 9-16 tokens with our model), [PR #35529][pr-35529], [AGENTS.md][agents]. On the rows per group: [PR #27909][pr-27909], [PR #29679][pr-29679], [PR #32470][pr-32470], [PR #35836][pr-35836]
- **Others:** [vulkancliff][cliff], [yoga-ai][yoga], [LunarG on `copy_only`][sdk-guide]
- **On this type of GPU:** Intel on [threads, registers and shared memory][intel], on [how shared memory limits the groups][intel-slm] and on [the mode with more registers][intel-grf] (written for its data center chips), [Mesa's code for shared memory][mesa-slm], Chips and Cheese on [Meteor Lake][cc-mtl] and [Battlemage][cc-bmg]
- **Measured data:** `results\first-session\074725_t1-gpu.json` (pass times), `results\drafting-ideas\dflash-7.rounds.json.gz` (logged rounds), `results\feasibility.md`, `experiments\LEDGER.md` (E020, E021, E025, E036, E037, E084, E085, E103, E104, E107, E120, E121), `results\patches\2026-12-25-0305-confirm\` (also the driver's limit for shared memory)

[types-456]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan-types.h#L456
[cpp-1888]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L1888
[cpp-3921]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L3921
[cpp-7303]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L7303
[cpp-9751]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L9751
[i-34078]: https://github.com/ggml-org/llama.cpp/issues/34078
[i-25356]: https://github.com/ggml-org/llama.cpp/issues/25356
[i-34152]: https://github.com/ggml-org/llama.cpp/issues/34152
[pr-27652]: https://github.com/ggml-org/llama.cpp/pull/27652
[pr-10991]: https://github.com/ggml-org/llama.cpp/pull/10991
[pr-27909]: https://github.com/ggml-org/llama.cpp/pull/27909
[pr-29679]: https://github.com/ggml-org/llama.cpp/pull/29679
[pr-32470]: https://github.com/ggml-org/llama.cpp/pull/32470
[pr-34507]: https://github.com/ggml-org/llama.cpp/pull/34507
[pr-35529]: https://github.com/ggml-org/llama.cpp/pull/35529
[pr-35836]: https://github.com/ggml-org/llama.cpp/pull/35836
[agents]: https://github.com/ggml-org/llama.cpp/blob/b13683/AGENTS.md
[cliff]: https://github.com/djcdevelopment/vulkancliff
[yoga]: https://github.com/francescobianco/yoga-ai
[yoga-0004]: https://github.com/francescobianco/yoga-ai/blob/main/patches/0004-vulkan-small-batch-matvec-chunks.patch
[intel]: https://www.intel.com/content/www/us/en/docs/oneapi/optimization-guide-gpu/2025-2/intel-xe-gpu-architecture.html
[intel-slm]: https://www.intel.com/content/www/us/en/docs/oneapi/optimization-guide-gpu/2025-2/thread-mapping-and-gpu-occupancy.html
[intel-grf]: https://www.intel.com/content/www/us/en/docs/oneapi/optimization-guide-gpu/2025-2/small-register-mode-vs-large-register-mode.html
[mesa-slm]: https://fuchsia.googlesource.com/third_party/mesa/+/main/src/intel/common/intel_compute_slm.c
[cc-mtl]: https://chipsandcheese.com/2024/04/08/intels-ambitious-meteor-lake-igpu/
[cc-bmg]: https://chipsandcheese.com/p/intels-battlemage-architecture
[sdk-guide]: https://vulkan.lunarg.com/doc/view/1.4.357.0/windows/getting_started.html
