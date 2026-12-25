# Is there a better helper than our DFlash for Qwen3.5-9B?

**Yes: DFlux. It passed all limits on 24 December 2026, so it gets a timed run.** Our own results are in "Measured here". The section after it shows whether the planned engine changes also work with DFlux. Everything from "How I compare helpers" on is the web research from before the counts: other people's figures, measured on their hardware, and my predictions as they were. Only section 5 is newer, from 25 December: it found no other helper worth a count.

**DFlux has been timed since, on 25 December, in one round (E047):** 2.79x in short answers and 2.20x in continuous writing, against 2.43x and 2.12x with DFlash. The speeds below are from before that. Unless marked as measured, they are calculated from counts, for this laptop (Core Ultra 7 155H, one 32 GB RAM stick). **All figures for continuous writing turned out too high,** because the RAM gets slower there than expected ([budget.md](../results/heat/budget.md)).

## Answer first

- **DFlux gets 17% more usable tokens per round on ordinary text:** 3.17 instead of 2.71 on 12 prompts. It is a helper made for exactly our 9B by a group at Shanghai Jiao Tong University (30 November 2026). It runs in llama.cpp b13683 once its tables are renamed; nothing has to be compiled.
- **That would raise the median of the 20 prompts from 2.15x to 2.41x** (calculated for the cool laptop, with the short word table). The official session measured more for our DFlash, 2.39x (over three rounds), partly because the engine without a helper slows down within its answers there. On that scale, DFlux would reach about 2.75x, and about 2.6x in continuous writing (predictions for the timed run: E047).
- **Better guesses alone still do not bring 3x at the median.** That takes 4.46 usable tokens per round, and DFlux gets 3.59 there. But it leaves more time per round: 3x would be reached at 196 ms, with our DFlash only at 174. Today, a round takes about 244 ms.
- **The planned engine changes P7, P10 and N10 work with DFlux too,** as far as the source code shows. Together they would shorten a round to about 226 ms, which makes 2.60x (calculated). **Newer, from the evening of 24 December:** all three are built, and after the first tests (E036, E046) the outlook is 2.77x ([plan](../experiments/PLAN.md)).
- **With thinking on, our present DFlash already gets 47% more on ordinary text** (E044), about 2.9x at the median of our five prompts (calculated). DFlux adds only 5% to that (E045), so our DFlash stays the helper for that comparison. For all 20 prompts with whole answers, I predict 2.9x in continuous writing (2.5-3.3, E048).
- **DFlash2 by SpaceB gets only 5% more** than our DFlash, so we do not pursue it. DFlash2 by oneiron-dev is no step up either, according to its maker's own test.
- **Training our own helper (N5): I still advise against renting a GPU now.** The attempt closest to our idea gained nothing on general answers. And DFlux is the free result of a far larger training run than we could pay for.
- **DFlux states no licence for its weights:** use it only for our own measurements, never pass on a copy, and name its authors with any result.

**Words used here**

- **Helper:** a small model that guesses the next few tokens, so that the 9B only has to check them. Also called a draft.
- **Round:** one cycle of guessing and checking. **Usable tokens per round:** the accepted guesses plus the one token that the 9B adds itself.
- **Ordinary text:** our factual, summary and creative prompts.
- **Word table:** the last part of a model. It gives every possible token a score.
- **Prompt collections:** Alpaca (short everyday requests), MT-Bench (chat questions of eight kinds), GSM8K (school maths), MBPP (small coding tasks).

## Measured here

Counted on 24 December 2026 in the break after round 1 of the official session (E042-E045). Usable tokens per round, 7 guesses, temperature 0:

| | Our DFlash | **DFlux** | DFlash2 by SpaceB | Our DFlash, thinking on | DFlux, thinking on |
|---|---|---|---|---|---|
| **20 tuning prompts:** the 12 with ordinary text | 2.71 | **3.17** (+17%) | | | |
| The 8 for code and reasoning | 5.21 | **5.68** (+9%) | | | |
| Median speedup, calculated | 2.15x | **2.41x** | | | |
| **Our five prompts:** factual | 2.85 | 3.34 | 2.95 | 3.81 | 4.36 |
| Summary | 2.73 | 2.95 | 2.92 | 4.37 | 4.37 |
| Creative | 2.04 | 2.45 | 2.15 | 3.06 | 3.12 |
| Code | 5.52 | 5.40 | 5.80 | 5.38 | 5.55 |
| Reasoning | 6.20 | 6.22 | 5.67 | 6.72 | 7.00 |
| Factual, summary and creative together | 2.49 | 2.87 | 2.62 | 3.67 | 3.85 |
| Median speedup, calculated | 1.92x | 2.25x | 1.95x | 2.94x | 2.94x |

- **How sure is the gain of DFlux?** It was better on all 12 prompts with ordinary text and on 7 of the 8 others. With other prompts, the gain on ordinary text would probably be 14-21% (95% range, from redrawing our 12 prompts at random). On 18 of the 20 prompts, both helpers wrote exactly the same text, so DFlux did not just get easier answers.
- **DFlux also works with the short word table,** which a timed run needs: factual 3.30 instead of 3.34, creative 2.48 instead of 2.45, with the same text. The other prompts have not been tried with it.
- **With thinking on, DFlux gains only 5% on ordinary text:** 3.85 against 3.67, each ± 0.12, so this may be luck. The limit was 8%, so our DFlash goes into the second comparison with thinking on. DFlux ran with the short word table here.
- **With thinking on, all 512 tokens per prompt were thinking.** So those two columns say nothing about the answer that follows, and there is far more to write in total.
- **Against my predictions:** all 15 values of DFlux and SpaceB's helper are inside the ranges (section 4, and E045 in the ledger). For our DFlash with thinking on, I expected too little: 3.6 usable tokens at the median, and it was 4.37.

**Only calculated or assumed so far**

- **Every speedup above.** I assume 43 ms of guessing per round for DFlux and 47 ms for SpaceB's helper. Only the 42.6 ms of our DFlash are measured.
- **Quality.** DFlux still has to pass the quick check with our ten questions.

**Flags for the timed run:** `-md models/gguf/qwen3.5-9b-dflux-Q4_0-d2t98k.gguf -ngld all --spec-type draft-dflash2 --spec-draft-n-max 7 --spec-draft-p-min 0`

## Do the planned engine changes work with DFlux?

**Written before the first tests of these changes.** The figures below are the older ones: P7 seems to save more than assumed here (E036, not confirmed), and N10's changed form has passed (E046). The current outlook is in the [plan](../experiments/PLAN.md).

**Yes, all three.** For this section, I read the source code of b13683 and calculated with logs that we already had. **Nothing was built or run for it.** Our own build was approved later for patches 0001-0003 and finished at 14:34 the same day, but nothing has been measured with it yet.

| Change | With DFlux? | Saves per round (calculated) | Why |
|---|---|---|---|
| **P7:** the GPU handles more rows of a matrix at once | **Works unchanged** | 4 ms (0-9), as with our DFlash | The saving is in the 9B's checking pass, which is the same with any helper. DFlux itself would gain 1 ms at most: in its number format, Intel chips already handle two rows at once |
| **P10:** the 9B's delta-net layers write their memory straight into the cache | **Works unchanged** | 2.4 ms (1.6-3.2), as with our DFlash | Only the 9B has such layers. DFlux taps the 9B at a different point, the input of a layer. Wrong guesses are undone in the same way |
| **N10:** a smaller copy of the 9B's word table | **Works as sketched** | about 11 ms (our DFlash: 13) | The server gives the extra file (`--lora`) only to the 9B and loads the helper without it. I found no check that forbids the two together. Every usable token costs 3.4 ms on the processor (E046), and DFlux gets more of them, so it saves slightly less |
| **The same for DFlux's own word table** | **Needs extra code** | about 5 ms | It suits this type: DFlux needs only its 16 best candidates, not a score for every token, and a miss costs no more than a guess. But it takes changes in `dflash.cpp` and `dflash2.cpp`, and a copy fitted to DFlux's own final states |

P9 makes no difference, because no pass has more than 8 tokens.

**What this makes at the median of the 20 prompts** (calculated, unless marked):

| | Cool laptop, as in the rest of this file | Short answers with pauses, as in the official session | Continuous writing, our target |
|---|---|---|---|
| Our DFlash today | 2.15x | **2.39x, measured** (three rounds) | about 2.3x |
| DFlux today | 2.41x | about 2.75x | about 2.6x |
| DFlux with P7, P10 and N10 | 2.60x | about 3.0x | about 2.8x |

- **So the target gets close, but 3x is probably still missed.** A smaller copy of DFlux's own word table would add about 2%.
- **The better helper brings more than the three engine changes together:** with our DFlash, they would make 2.33x on the cool laptop.
- **For continuous writing,** I used the slower passes of the hot laptop (E021): 205 ms per token without a helper, 283 ms per round, and 260 ms with the three changes. N10 saves about 16 ms there instead of 11, because the full word table takes longer to read.
- **Two corrections of 24 December are in this table.** N10 saves less than in my first version (11 instead of 18 ms per round), because E046 corrected its processor time. And the last two columns are now calculated prompt by prompt, with the round costs measured in round 1, which makes them slightly higher.

### Where the guessing time goes

Calculated for the cool laptop. The times of the single steps come from the GPU log of the hot one (E031, `results\first-session\perf-logger\`), multiplied by 193/205. **Takeover:** after each check, the helper takes over the 9B's inner state for the checked tokens.

| Part | DFlux | Our DFlash |
|---|---|---|
| Takeover | 3 ms | 4 ms |
| Matrices of the 5 or 6 layers | 21 ms | 24 ms |
| Attention, norms and other small steps | 1.5 ms | 1.5 ms |
| Short word table | 8 ms | 8 ms |
| Finding the best candidates | 1.5 ms | 1.5 ms |
| Only in this type: mixing neighbouring positions (convolutions) | 1.5 ms | |
| Only in this type: correcting neighbouring guesses | 0.5 ms | |
| **GPU together** | **37 ms** | **39 ms** |
| Start of the takeover, which the engine's clock misses | -1.5 ms | -1.5 ms |
| Preparing the steps, waiting, handing over | 5-6 ms (assumed) | 5 ms (what is left) |
| **Guessing time on the engine's clock** | **about 41 ms (38-44)** | **42.6 ms, measured** |

- **My 43 ms for DFlux were probably 2 ms too many.** That would turn 2.41x into 2.43x, so I keep 43 until it is measured.
- **The two extras of this type cost only about 2 ms.** In return, DFlux has one layer less. It reads 865 MB per round, our DFlash 982.
- **Less of our DFlash's time is unexplained now:** 5 instead of about 10 ms (`research\round-anatomy.md`, section 3). With 8 tokens, the GPU reads these matrices more slowly than the 30 GB/s assumed there.
- **Why the clock misses the start of the takeover:** it runs while the processor still picks tokens. Only then does the next guess begin, and it has to wait for the end of the takeover.
- **Part of the 5-6 ms:** the engine builds its list of steps anew for every takeover and every guess. DFlux's list for a guess has 572 entries, ours 219.
- **In long chats, DFlux should guess faster than our DFlash.** Four of its five layers look back only 512 tokens, while all six of ours look at the whole chat. At 4,000 tokens, that would be about 4 instead of 15 ms (not tested).

### What to check once tests can run

1. **In the timed run of DFlux:** the guessing time in the engine's log (`dur(b,g,a)`, the middle value) against the 41 ms.
2. **E040, the GPU log of real rounds,** with DFlux as well. It needs no build and shows the real split.
3. **Before keeping a shape from P7:** the guessing time too. The planned test runs the 9B alone, but two of the switches also change the helper's matrices (`GGML_VK_MMVQ_SUBGROUP`, `GGML_VK_MMVQ_LARGE_M`). A third one, `GGML_VK_RM_STDQ_INT`, changes all matrices of the helper and the 48 tiny 8-bit ones of the 9B, which take about 3 ms per pass. No planned test covers it.
4. **When building N10:** its second file (the further columns) must be used for the 9B only, like the first. DFlux has a word table of its own with fewer rows, so the file would not fit there.

**From here on: the research from before the counts,** except for section 5.

## How I compare helpers

- **Speedup here = usable tokens x 164 / (201 + guessing time in ms).** One token without a helper takes 164 ms. Checking 8 tokens takes 201 ms, including everything around it. Our DFlash needs 42.6 ms for its guesses (`results\drafting-ideas.md`).
- **At most 7 guesses,** because a pass of 9 tokens takes three times as long as one of 8. I converted figures for 12 or 15 guesses to 7, assuming that each guess is equally likely to be right. On z-lab's own figures for 7 and 15 guesses, this was off by 1-4%.
- **Figures from different pages cannot be compared directly.** Thinking alone changes a lot: our DFlash gets 4.61 usable tokens on MT-Bench with thinking on and 7 guesses ([z-lab](https://huggingface.co/z-lab/Qwen3.5-9B-DFlash)), but only 3.66 with thinking off, even with 15 guesses ([DForkTree paper](https://arxiv.org/abs/2611.12356), both at temperature 0). Our tests run with thinking off.

## 1. DFlash2 by oneiron-dev

[Model page](https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash2-GGUF), Apache-2.0. Measured by its maker: 80 MT-Bench prompts, temperature 0, 12 guesses, RTX 4090, llama.cpp b13526. The thinking mode is not stated.

| | Maths | Extraction | Reasoning | Writing | Coding | Role play | Science | Humanities | All |
|---|---|---|---|---|---|---|---|---|---|
| Usable tokens | 6.52 | 5.05 | 4.52 | 4.49 | 4.03 | 3.67 | 3.64 | 3.28 | **4.21** |

- **Plain DFlash got 4.34 in the same test** (number of guesses not stated). DFlash2 was 1.3% faster there, which is within the noise. With 7 guesses, both would get about 3.8 (calculated).
- **Size:** 1.17 GB, ours has 0.97 GB. It reads about 1,000 instead of 878 MB per round, so guessing would take about 52 instead of 42.6 ms here (calculated).
- **Flags:** `--spec-type draft-dflash2 --spec-draft-n-max 7 --spec-draft-p-min 0`. It needs b12377 or newer, so b13683 works.
- **It was trained to guess 15 tokens at once.** When asked for 7, b13683 shortens the whole block, which can cost accepted guesses ([open PR #35503](https://github.com/ggml-org/llama.cpp/pull/35503)). DFlux and SpaceB's helper are made for exactly 7.
- **Verdict: about 1.8x at the median here, against 1.9x with our DFlash** (calculated). I give it a 10-15% chance of a clear win. Not worth a count.

## 2. Other helpers for this 9B

Usable tokens on ordinary text, measured by others unless marked. "Temp." is the temperature.

| Helper | Maker, licence | Usable tokens on ordinary text | Conditions | Runs in b13683? |
|---|---|---|---|---|
| **Our DFlash** (z-lab, June), for comparison | z-lab with Modal, Apache-2.0 | Alpaca 3.05, MT-Bench 3.66. With 7 guesses 2.93 and 3.39 (calculated) | 15 guesses, temp. 0, thinking off (DForkTree paper) | Yes |
| **[DFlux](https://huggingface.co/SJTU-DAI-Sys/Qwen3.5-9B-DFlux)**, 2.44 GB | Shanghai Jiao Tong University. Code Apache-2.0, **no licence stated for the weights** | Alpaca **3.61** at temp. 0 and 3.45 at temp. 1. MT-Bench **3.81** at temp. 1 | 7 guesses. Thinking not stated, off in the published test scripts | **Yes, tested here,** after renaming and converting. Made for SGLang |
| **[DFlash2 by SpaceB-Lab](https://huggingface.co/SpaceB-Lab/Qwen3.5-9B-DFlash2)**, 2.94 GB | SpaceB-Lab, Melbourne, Apache-2.0 | About 3.2 over 104 prompts. Chat about 3.1, creative 2.4, long documents 2.3-2.8 (derived from speedups) | 7 guesses, temp. 0, [tested by FastFlowLM](https://huggingface.co/FastFlowLM/Qwen3.5-9B-DFlash2-NPU2) on an AMD NPU. Its maker gives no figures | **Yes, tested here,** after converting |
| **[FoRE](https://huggingface.co/byadecha/Qwen3.5-9B-FoRE)**, 2.10 GB | UNC Charlotte, Apache-2.0 | MT-Bench 4.45, but only with 8 alternative chains checked at once, which is far too slow here. **Not measured as a normal helper** | 15 guesses, temp. 0, thinking not stated. More in section 5 | Yes, after converting |
| [EAGLE-3 by yuyijiong](https://huggingface.co/yuyijiong/Qwen3.5-9B-Eagle3) | One person, Apache-2.0 | MT-Bench 2.45 with 3 guesses, 2.80 with 7 | Temp. 0, thinking not stated | Not checked, too weak |
| [Flow-Drafter v2](https://huggingface.co/selimaktas/Flow-Drafter-9B-v2) | One person, Apache-2.0 | MT-Bench 2.05 | 5 guesses, temp. 0, thinking not stated | No, vLLM only |
| [ChainFlow](https://arxiv.org/abs/2611.08669) | Research paper | 2.66 over all its text types | Tree of 32 guesses, temp. 0, thinking not stated | No, vLLM only |
| [SoloSpec add-on by oneiron-dev](https://huggingface.co/oneiron-dev/Qwen3.5-9B-SoloSpec-LoRA), 0.13 GB | Method by NVIDIA, file Apache-2.0 | 1.84 over 581 prompts, mostly tests of following instructions | Small tree, temp. 0, thinking off | No, own program for NVIDIA cards. [PR #35316](https://github.com/ggml-org/llama.cpp/pull/35316) is open and only for another model |

**Also checked**

- **MTP heads:** up to 24 December, every one I found was Qwen's original head again. One retrained head has turned up since, DLoop-MTP (section 5).
- **Helpers that place branches** ([DForkTree](https://arxiv.org/abs/2611.12356), DDTree) get 4.1-4.3 usable tokens on Alpaca with thinking off, but they check 32 guesses per pass. Such a pass takes about 3-3.7 times as long as one token here, so at most about 1.3x would be left (calculated). Our own version with 7 places is idea N4.
- **Copies of z-lab's draft:** modal-labs (the same June version), unieai and alhparsa (the older April version).
- **A 2-bit copy of our draft** (MikhailSt, 0.57 GB) comes without results. Our own 2-bit test lost 12-18% of the tokens.
- **Nothing found for this 9B:** LiLiCorr, DSpark, P-EAGLE, xPress, JetSpec, Domino, DSpine, DSpruce, MFD, FlashMap, and any DFlash2 from z-lab, Red Hat or vLLM.
- **Engines:** llama.cpp's main branch documents no newer helper type that matters here. OpenVINO GenAI 2026.5.1 accepts DFlash2 helpers as a preview ([PR #4847](https://github.com/openvinotoolkit/openvino.genai/pull/4847)), but I found no test with Qwen3.5.

### Why DFlux comes first

**1. The method wins when everything else is equal.** The authors trained four kinds of helpers for this very 9B on the same 80,000 samples ([paper](https://arxiv.org/abs/2611.33004), 7 guesses, temperature 1):

| | DFlash | DFlash2 | DSpark | DFlux |
|---|---|---|---|---|
| Alpaca | 2.71 | 3.05 | 3.06 | **3.09** (+14% over DFlash) |
| MT-Bench | 3.08 | 3.48 | 3.51 | **3.65** (+19%) |

**2. The released file had far more training:** 1.4 million samples, including 200,000 real user chats, on 16 GPUs.

**3. It also looks better than the file we use.** At temperature 0 and with 7 guesses, it gets 23% more usable tokens on Alpaca, 26% more on GSM8K and 11% more on MBPP than z-lab's draft with thinking off. **This compares two different test setups,** and z-lab's side is converted from 15 guesses. For three other models, the same group reports 17-27% more than the public DFlash on Alpaca and MT-Bench.

### Can DFlux run in llama.cpp?

**Yes, in b13683 without any change to the engine** (tested on 24 December). Before the test I was 80% sure, because of what I had compared in the source code of both sides:

- **The same:** the layer design, the step that corrects neighbouring guesses, the way it looks back at the text, and the choice of the 9B's layers that it reads. The file size fits the parameter count I calculated for this design.
- **Its settings differ from SpaceB's DFlash2 helper in only seven values,** and llama.cpp reads all seven from the file. They are listed in `research\dflux_to_dflash2.py`.
- **One small difference:** DFlux corrects its 16 best candidates and then picks from the whole vocabulary. llama.cpp picks only among those 16. That should rarely matter.
- **A shorter word table works with DFlash2,** according to the source: b13683 expands the short list to full size before it picks the candidates.

## 3. Training our helper further (idea N5)

**My advice: do not rent a GPU now.** DFlux has won the count, and it cost nothing. FoRE could also answer for free whether training on answers without thinking helps.

**Who has tried it for this 9B**

| Who | What | Usable tokens on ordinary text |
|---|---|---|
| [satellitedown](https://huggingface.co/satellitedown/Qwen3.5-9B-RANA-abliterated-drafter-GGUF), closest to our idea | z-lab's draft, trained on 3,982 general answers and on agent sessions. A 4-bit file of an edited version of this 9B wrote them | **No gain:** 4.14 → 4.13 on held-out general answers, 3.54 → 3.40 on prose in a small server test (thinking on, temp. 0.6). Agent sessions gained 44% |
| oneiron-dev | Several retrained helpers for exactly this 9B | 3% fewer than plain DFlash (section 1) |
| z-lab | Retrained its April draft; the result is the file we use | MT-Bench 4.53 → 4.61, +1.7% (7 guesses, temp. 0, thinking on) |
| [FoRE](https://github.com/uncc-efficient-ai/FoRE) | z-lab's April draft, trained on 97,896 answers written with thinking off | Not published for normal use. **Counting it here is a free test of N5** |

**On other models,** better training methods gained 5-7% on Alpaca and 8-10.5% on MT-Bench ([D-PACE](https://arxiv.org/abs/2605.18810)), or 13-14% with 1.4 million conversations on 64 GPUs ([LiLiCorr](https://arxiv.org/abs/2608.20530)).

**What it takes**

- **Data:** about 100,000 prompts from open collections, with answers written by our exact model file, thinking off.
- **Tools:** FoRE's training script supports this 9B with thinking off. Others are [LEGOSpec](https://github.com/SJTU-DAI-Sys/LEGOSpec) (DFlux) and SpecForge.
- **GPU time:** about 10-40 hours on one large GPU per attempt, including writing the answers. I scaled this from published runs with other models.
- **Price:** [RunPod](https://www.runpod.io/pricing) asked $2.69 per hour for an RTX PRO 6000 and $5.29 for an H200 on 15 December. That makes about **$30-210 per attempt**. Several attempts are normal, so $300-600 in total is realistic (my estimate).

**How likely on ordinary text (my judgement):** 10% more usable tokens about 15%, 20% more about 3-5%.

**What would change my advice**

- **FoRE passes the limit in section 4.** Then training on answers without thinking works for this 9B.
- **DFlux runs and wins. This has happened.** So if we ever train a helper, it should be DFlux, not our present one. Its authors would have to allow that first, because the weights have no licence.
- **The goal becomes speed for one narrow kind of text,** such as the sessions of one coding agent. That is where training clearly paid off.

## 4. Ranking: three helpers worth a count

**These are predictions from before the counts, left unchanged.** Usable tokens per round, 7 guesses, our five prompts, likely range in brackets:

| | Our DFlash (measured) | 1. DFlux | 2. SpaceB DFlash2 | 3. FoRE |
|---|---|---|---|---|
| Factual | 2.85 | 3.33 (3.0-3.6) | 3.0 (2.7-3.3) | 2.9 (2.5-3.2) |
| Summary | 2.73 | 3.14 (2.8-3.4) | 2.8 (2.5-3.1) | 2.75 (2.4-3.0) |
| Creative | 2.04 | 2.35 (2.1-2.5) | 2.2 (2.0-2.4) | 2.05 (1.8-2.3) |
| Code | 5.52 | 5.8 (5.2-6.2) | 5.5 (4.9-6.0) | 5.2 (4.5-5.7) |
| Reasoning | 6.20 | 6.5 (6.0-6.9) | 6.2 (5.6-6.7) | 5.9 (5.2-6.5) |
| Guessing time | 42.6 ms | 43 ms (calculated) | 47 ms (calculated) | 37.5 ms (calculated) |
| Speedup in the order above (calculated) | 1.92 / 1.84 / 1.37 / 3.72 / 4.17 | 2.24 / 2.11 / 1.58 / 3.90 / 4.37 | 1.98 / 1.85 / 1.45 / 3.64 / 4.10 | 2.00 / 1.89 / 1.41 / 3.58 / 4.06 |
| **Median** | **1.92x** | **2.24x** (2.0-2.4) | **1.98x** (1.8-2.2) | **2.00x** (1.7-2.2) |
| Chance to pass the limit below | | **60%** | 25-30% | 20-25% |
| What else the count shows | | | Whether converting works at all, because nothing has to be renamed | Whether training on answers without thinking helps (N5) |

**The guessing times need a short word table.** None of the three downloads has its own; they borrow the 9B's full one. For a count that does not matter. For timed runs, there is now a version of DFlux with the 98,304 rows from our DFlash file (step 5 below). Without it, DFlux would drop to about 2.0-2.1x.

### Limits for going on, set before any count

1. **Is the file right?** If code or reasoning gets fewer than 4 usable tokens, suspect the conversion first, not the helper.
2. **Early stop on our five prompts:** drop a helper if factual, summary and creative together do not beat our DFlash. It has 2.49 there: 456 accepted guesses in 307 rounds.
3. **Go on to a timed run** if both hold on the 20 tuning prompts, compared with our DFlash on the same prompts (E015):
   - The 12 ordinary prompts together are at least **8% faster** (calculated). That means 8% more usable tokens for DFlux, 10% for SpaceB and 5.5% for FoRE.
   - The 8 code and reasoning prompts together are at most 5% slower.

The difference between two counts over 12 prompts has a standard error of about 3% (calculated), so a gain of 8% is unlikely to be luck. It does not cover the choice of prompts. After the timed run, the usual quality check applies.

### Files

| File | Bytes | SHA-256 |
|---|---|---|
| `SJTU-DAI-Sys/Qwen3.5-9B-DFlux`, `model.safetensors`, revision `bdbf5e3626bae19d4bb077eb2451a278d0d211a0` | 2,437,855,568 | `f5631cfa31a3501d1e33fe79e53245d3a9cc8ef4ecbc91adc2fcf1492f8eda6d` |
| `SpaceB-Lab/Qwen3.5-9B-DFlash2`, `model.safetensors` and `config.json`, revision `4be391355f23a15232b4a6f8aec5532d5e0a2896` | 2,941,252,968 | `a331c7764328e2c08dc89f4daf7197b1b0e2cdb186afce67128ff30777e6f81f` |
| `byadecha/Qwen3.5-9B-FoRE`, `model.safetensors` and `config.json`, revision `6aa7773e49e90b21316dec353f7f34083ea5c681` | 2,097,259,104 | `2d560fd564a3719785516d801eb34cb0fa7bc8f23824334d91a57ae466659ea7` |

Bytes and hashes are those of `model.safetensors`. **Everything else is here already:** llama.cpp's converter in `engines\src\llama.cpp-b13683\src\`, and Qwen's `config.json` and tokenizer in `models\openvino\Qwen3.5-9B-int4-ov\`.

**FoRE has not been downloaded.** Get it only if N5 comes up again; the steps below do not cover it.

### Steps (all done on 24 December, to make the files again)

Run everything from the project folder, never from inside a downloaded one. This is not the blocked engine build: nothing is compiled. **Steps 1-3 load the chip, the RAM and the disk, so never run them beside a timed test or a RAM test** (E034, E035). Beside other counts they do no harm.

**1. Download and check** both helpers, with the commands in `models\MANIFEST.md`.

**2. DFlux only: rename its tables.** The first command prints the real names. The script stops if a table is unknown, missing or has the wrong shape. It also writes the `config.json`: SpaceB's, with seven values changed.

```powershell
python -I research\dflux_to_dflash2.py names models\hf\Qwen3.5-9B-DFlux\model.safetensors
python -I research\dflux_to_dflash2.py rename --dflux models\hf\Qwen3.5-9B-DFlux --spaceb models\hf\Qwen3.5-9B-DFlash2-SpaceB --out models\hf\Qwen3.5-9B-DFlux-as-DFlash2
```

**3. Convert and compress, SpaceB first,** because it needs no renaming. The conversion runs offline in the Python of `engines\ov-export\`, which has `torch` and `transformers`. It took about 95 seconds per helper and less than 3 GiB of RAM. Afterwards the script compares the settings in the new file with the `config.json`.

```powershell
$python = "engines\ov-export\venv\Scripts\python.exe"
$quantize = "engines\llama.cpp-b13683-vulkan\llama-quantize.exe"
& $python -I research\dflux_to_dflash2.py convert models\hf\Qwen3.5-9B-DFlash2-SpaceB models\gguf\qwen3.5-9b-spaceb-dflash2-BF16.gguf
& $quantize --tensor-type selector=q8_0 models\gguf\qwen3.5-9b-spaceb-dflash2-BF16.gguf models\gguf\qwen3.5-9b-spaceb-dflash2-Q4_0.gguf Q4_0
& $python -I research\dflux_to_dflash2.py convert models\hf\Qwen3.5-9B-DFlux-as-DFlash2 models\gguf\qwen3.5-9b-dflux-BF16.gguf
& $quantize --tensor-type selector=q8_0 models\gguf\qwen3.5-9b-dflux-BF16.gguf models\gguf\qwen3.5-9b-dflux-Q4_0.gguf Q4_0
```

`selector` stands for the three tables of the step that corrects neighbouring guesses. They stay in 8 bits, because that costs almost no time: a round reads only a few of their rows.

**4. Count,** once the engine is free. The script holds the engine lock. `limits.py` compares the result with our DFlash and applies the limits above. Run the two `-tuning` counts only if it does not report an early stop. It also needs E015, our DFlash on the 20 prompts.

```powershell
python -B results\feasibility\run_config.py run dflux-7 --work <work folder>
python -B results\feasibility\run_config.py run spaceb-7 --work <work folder>
python -I results\feasibility\limits.py
python -B results\feasibility\run_config.py run dflux-7-tuning --work <work folder>
python -B results\feasibility\run_config.py run spaceb-7-tuning --work <work folder>    # never run: left out in favour of the others
python -B results\feasibility\run_config.py run dflash-7-thinking --work <work folder>
```

**5. For timed runs: add the short word table to DFlux** and try the result with two prompts. The last line is the count with thinking on (E045).

```powershell
python -I research\trim_mtp.py --mtp models\gguf\qwen3.5-9b-dflux-Q4_0.gguf --out models\gguf\qwen3.5-9b-dflux-Q4_0-d2t98k.gguf --table-from models\gguf\qwen3.5-9b-zlab-dflash-Q4_0-raw-d2t98k-Q4_0.gguf
python -B results\feasibility\run_config.py run dflux-7-98k --prompts factual,creative --work <work folder>
python -B results\feasibility\run_config.py run dflux-7-98k-thinking --work <work folder>
```

**Deleted afterwards:** the renamed copy of DFlux and the two BF16 files, 7.8 GB together. Steps 2 and 3 make them again.

## 5. Newer helpers, and branches with more places (25 December 2026)

**Web research only: nothing was downloaded, counted or timed.** Figures come from the makers' own pages and papers unless marked as calculated or guessed. Most papers were read through automatic summaries. A rival has to promise more than DFlux: 3.17 usable tokens on the 12 ordinary prompts (E042), and 3.61 on Alpaca in its makers' own test, with 7 guesses.

**Result: no published helper for this 9B is worth a count now.** These were missing above, or covered only in part:

| Helper | Guesses, size, licence | Usable tokens, by its makers | Runs in b13683? (judged by its form, not tried) | Verdict |
|---|---|---|---|---|
| [FoRE](https://huggingface.co/byadecha/Qwen3.5-9B-FoRE), October | 15; 2.10 GB; Apache-2.0 | With 8 alternative chains per round: MT-Bench 3.46 (plain DFlash) → 4.45, average of 7 tests 5.78 → 6.87. With a second helper pass: 8.84. **For a single chain: no figure** | Yes, as DFlash, without renaming | Trying 8 chains explains about 21 of the 29% on MT-Bench, so its training brings perhaps 6-10% (rough calculation). DFlux brings 17% (E042). Under 5% that FoRE beats it (guess): only a free test of N5 |
| [DLoop-MTP](https://huggingface.co/naver-ai/DLoop-MTP-Qwen3.5-9B) by NAVER, October ([paper](https://arxiv.org/abs/2610.07659)) | 3, or up to 51 while it is sure; 0.49 GB; none stated for the weights | Alpaca 2.78 (Qwen's own head) → 2.81 with 3 guesses, 3.41 with up to 51 | Yes, as MTP | The first retrained MTP head for this 9B, but behind DFlux on ordinary text |
| [MMFlash](https://huggingface.co/FSCCS/Qwen3.5-9B-MMFlash), November ([paper](https://arxiv.org/abs/2611.18482)) | 15; 2.10 GB; Apache-2.0 | 4.95 (plain DFlash) → 5.60 in seven tests with images. None for text | Yes, as DFlash | Trained on questions about images |
| [DLite](https://huggingface.co/SJTU-DAI-Sys/Qwen3.5-9B-DLite) by DFlux's makers, October | 7; 2.45 GB; none stated | None for the 9B. With Qwen3-4B, DFlux is ahead in all ten tests (Alpaca 4.03 against 3.56) | No | Weaker than DFlux |
| [FuseSpec](https://huggingface.co/jyohukuchan/Qwen3.5-9B-FuseSpec), 24 December ([paper](https://arxiv.org/abs/2612.37709)) | Blocks of 8 in up to 8 branches; 0.40 GB; Apache-2.0 | 2.68 with 4 branches, 2.12 on chat | No | 22-39% behind a DFlash2 helper, by its own page |

- **Known helpers in new packages:** FastFlowLM's file for AMD's AI chips is SpaceB's DFlash2 (E043). The EAGLE-3 files by BLR2 and dobriak come without figures; one of them was counted in E003 (1.98 usable tokens). The smaller and 4-bit files found are copies of z-lab's draft.
- **Not found for this 9B:** DSpark, a DFlash2 by z-lab, Red Hat or vLLM, a second version of DFlux, a helper with 11 guesses, or one trained for branches. NVIDIA's SoloSpec and [LinearSpec](https://arxiv.org/abs/2612.02985) are only announced. Searched: Hugging Face's lists, and the newest 100 papers on drafting (back to 29 November).

### Branches with more places (N25, E103)

- **E103 already chooses its places by the newest published rule for this kind of helper:** the helper's odds multiplied along each path, the most likely places first ([PASTree](https://arxiv.org/abs/2612.38485), 23 December). DFlux's makers publish nothing about branches (paper, README and file list of their code).
- **But little of such a gain arrived as speed elsewhere.** Two papers tested nearly the same combination, on much faster chips: a DFlash2 helper with 7 guesses, and Qwen3.8-27B, which carries the same kind of running state as the 9B (a summary that changes with every token).

| Paper | Places | Usable tokens against 7 guesses in a row | Speed against 7 guesses in a row |
|---|---|---|---|
| PASTree | 24 | +22% | +5%, and slower without its own new GPU program for the running state |
| [PlateauTree](https://arxiv.org/abs/2612.40521), 24 December | 15 | Chat +12%, questions about images +17 to +28%, school maths -8%, code -18% | **2-29% slower in every test with one user** |

- **What this means for N25: E104 alone does not settle it.**
  - With 8 more tokens per pass, PlateauTree's rounds got 16-37% longer (calculated from its tables). E103 allows about 10% here, 22 of 212 ms.
  - E104 times 16 tokens in a row, so the cost of the branches themselves comes on top. E103 counts 5 ms for them, an estimate made for 7 places ([branching drafts](branching-drafts.md)). With 15 places, more updates of the running state repeat, so perhaps 7 ms (guess). Then each token above 8 may cost only 1.9 instead of 2.1 ms (calculated).
  - **How many updates repeat can be counted on the recording,** in seconds and without an engine.
  - In favour of this laptop: that step takes only 2.3 of 205 ms per pass here (E031), so the loss may be smaller than in the papers (guess).
- **Small extras, none of which changes the plan:**
  - Word statistics bring 0.7% beside the helper's own pair scores and 1.9% in their place ([DForkTree](https://arxiv.org/abs/2611.12356), appendix H, Qwen3.5-4B).
  - A number of places that changes from round to round brought about as much as the best fixed one ([CaDDTree](https://arxiv.org/abs/2606.01813)).
  - Sharper or flatter odds saved 10-14% of the passes, but with 256 places and other helpers ([paper](https://arxiv.org/abs/2612.04869)). Here, 0-2% are likely (guess). The recording can show that as well.
- **Training a helper for branches** brought 6.4% with Qwen3-4B ([TreeSpark](https://arxiv.org/abs/2610.20175)).
- **The best hint for N5 and N12 is [DASH](https://arxiv.org/abs/2612.38234)** (23 December, Qwen3.8-27B): branches, the states of rejected guesses and a second helper pass give 7.07 instead of 4.37 accepted guesses, but only 4-9% more speed on an H200. Leaving out one part at a time shows 13% for the branches and 5% for the rejected states. It names no weights or code.
- **Not verified:** that any of these files converts, whether thinking was on in most of these tests, and which chip PASTree used for the 27B.

## Side finding: thinking on (C8, E044, E045)

- **On chat questions, drafting should gain more with thinking on.** At 4.61 usable tokens on MT-Bench, our DFlash would reach about 3.1x here, against about 2.3x with thinking off (calculated from two different test setups, see "How I compare helpers").
- **Our counts agree, but DFlux hardly adds to it** (E045, see "Measured here"). Thinking text is easier to guess for both helpers, which may leave less room for the better one.
- **It does not shorten the wait for an answer,** because there is far more to write. I predict about 2.5 minutes with thinking on and our DFlash. The same answer without thinking takes about 1.5 minutes, even without a helper (E048).
- **It may not hold for every prompt:** for one coding prompt, a DFlash developer saw the opposite effect (`experiments\IDEAS.md`, C8).
- **Thinking on is the model's default,** by Qwen's own [model card](https://huggingface.co/Qwen/Qwen3.5-9B): "Qwen3.5 models operate in thinking mode by default". By its source code, `llama-server` switches it on as well. But we use Unsloth's version of the file, and the template inside it has thinking off unless a program asks for it. So other programs may not think by default with the same file.
- **My prediction for our five prompts** was about 3.6 usable tokens at the median (E044); the count gave 4.37. The prediction rested on these figures, all from other people:

| Our DFlash, 7 guesses | Chat (MT-Bench) | Maths (GSM8K) | Code (MBPP) | Prose |
|---|---|---|---|---|
| Thinking on, temp. 0 ([z-lab](https://huggingface.co/z-lab/Qwen3.5-9B-DFlash)) | 4.61 | 5.40 | 5.38 | |
| Thinking off, temp. 0, converted from 15 guesses ([DForkTree paper](https://arxiv.org/abs/2611.12356)) | 3.39 | 5.30 | 4.84 | |
| Thinking on, temp. 0.6, with an edited version of this 9B and other prompts ([satellitedown](https://huggingface.co/satellitedown/Qwen3.5-9B-RANA-abliterated-drafter-GGUF)) | | | 3.96 | 3.54 |

### How to check quality with thinking on

**Adopted on 24 December, before any of these runs,** and also for the headline with thinking off, for our DFlash and DFlux. The rules are in `experiments\RULES.md`, "Reading the answers back". This section gives the reasons.

**Read the texts back.** The plain 9B reads every text that a setup with a helper wrote in one headline run, thinking included. At each place, we compare the token that was written with the one that the 9B itself rates best.

- **Why this works:** at temperature 0, a helper may change how fast the tokens come, but not which ones. So every token has to be the 9B's own best choice or nearly tied with it. Damage shows up as a token that the 9B would clearly not have written, however late in a long text.
- **Clearly wrong** means that another token scores more than 0.32 higher. That is the limit from E010: as much as the 9B's own 4-bit compression typically shifts such a gap.
- **Passed if** the texts written with a helper have, per 10,000 tokens, at most 1.5 times as many clearly wrong tokens as those of `server-default`, plus 1. The default's own texts serve as the measure, because reading in large portions rounds differently from writing. They are counted first, and that number is saved before any text written with a helper is read.
- **What it catches with thinking on:** a fault that spoils one token in 2,000, so about one per answer. It would add about 20 clearly wrong tokens to one headline run of about 40,000 tokens (predicted length). That stands out as long as the default's own texts contain few of them, which nobody has counted yet.
- **Weak point with thinking off: chance.** I made these limits for 40,000 tokens, but with thinking off, the default writes only about 8,000 in its run. If none of them is clearly wrong, a helper is already above the limit with 2 among its 18,000. A helper without any fault would be above it in 15-25% of cases if rounding alone makes 0.5 to 4 in 10,000 tokens clearly wrong. With thinking on, it would be 1-5% (all calculated). More rounds do not help, because they ask the same questions and get the same texts.
- **So there is one more rule with thinking off,** decided on 24 December, also before any count: above the limit, a helper fails only if one without any fault would get such a result in less than 5% of cases. Otherwise the check stays open, and the exam decides. If the default has no clearly wrong token, a helper then fails from 8 or 9 on. A fault that spoils one token in 1,000 is still caught, because it makes about 18. With thinking on, the limit alone decides, because there is enough text.

**The script is `research\read_back.py`.** Its self-test passed on 24 December, and it noticed all nine faults that I put into copies of the script. **Steps 2 and 3 have not run yet,** because they need the engine. The main work, reading texts and finding the best token at every place, comes from `word_table_test.py`, which did both in E033. In this order, and only while no benchmark is running:

| # | Command, always after `python -I -B research\read_back.py` | What it does | Time (estimate) |
|---|---|---|---|
| 1 | `check --work DIR` | Tests the script with made-up data, without the engine | Seconds |
| 2 | `trial` | Reads three short answers of `server-default` from round 1, then the same ones with 20 wrong tokens put in. It has to find all 20 | 2 minutes |
| 3 | `count` and the names of all runs of one headline round, in any order | Counts `server-default`, saves that number, then counts the helpers and prints the verdicts | 20-30 minutes |

- **For each setup, it reports** the tokens checked, those that are not the 9B's first choice, the clearly wrong ones and the limit. It also says how often a helper without any fault would get such a result by chance. The verdict is PASSED, FAILED, OPEN or NOT VALID.
- **Two more conditions,** also adopted. The result is NOT VALID if less than 75% of the tokens can be checked on either side. If a character needed several tokens, the harness saves no token IDs for that answer. The script then splits the text into tokens again, and leaves the answer out if their number differs. This works well: 148 saved answers whose tokens we know, about 39,400 tokens and partly the same texts, came out exactly as written. In the trial, at least 97% of the unchanged tokens have to be the 9B's first choice.
- **It never shows or saves a prompt or an answer.** For a clearly wrong token, it saves the two words, but not for summary prompts and held-out prompts.

**In addition, the normal exam with thinking off** for exactly this setup, 8-10 minutes. It counts right answers with the same engine and the same helper. If DFlux becomes our main setup, our DFlash has to take it separately.

**What this does not show:** how many answers are right with thinking on. If we want to write that, half of the exam is the smallest step:

- Our DFlash answers 24 of the 48 questions with thinking on, about 40 minutes. `server-default` answers only those that went wrong, about 5 minutes each, because a right answer shows no damage (both times are estimates).
- **An answer is lost** if our DFlash gets it wrong and the default gets it right. At most 1 lost: passed. Exactly 2: the other 24 questions decide, and none may be lost there. 3 or more: failed.
- **It catches less than reading back:** a setup that spoils one answer in five in 95% of cases, one in ten in 63%. And luck alone could fail it: in 8% of cases, if rounding alone changes 3% of the answers (all calculated, if 22 of the 24 questions count).
- **It needs changes to the harness.** Those in `exam.py` are possible only until the first setup with a helper has taken the exam. After that, the command refuses to run with a changed file.

**Why the existing checks are not enough:** `ties` looks only at the first different token of each answer and does not accept headline runs. The ten questions and the exam refuse every setup with `+thinking` in its name, and the exam allows only 200 tokens per answer.

## What I could not verify

- **The thinking mode in DFlux's paper.** It is not stated. For our choice it no longer matters, because DFlux also leads in our own count with thinking off.
- **DFlux's licence.** None is stated for the weights. So use them only for our own measurements, never pass on a copy, and name the authors with any result.
- **Which version of z-lab's draft the DForkTree paper tested.** I assume the June version, which is the one we use.
- **That P7, P10 and N10 work with DFlux.** This comes from reading the source code. All three have been built since, but none has run with DFlux yet, and nobody has started the server with `--lora` and a helper together.
- **Guessing times,** except for our DFlash. In sections 1-4, I assumed that they grow with the data read per round, plus a few ms for extra steps. The split in "Where the guessing time goes" uses step times of the 9B, logged on the hot laptop. Its 4-bit format (Q4_K) stands in for that of the helpers (Q4_0).
- **That `read_back.py` works with the real engine.** Its self-test uses made-up data. Its step `trial` will show it.
- **FoRE as a normal helper.** Its maker says that it "has not been tested in other DFlash integrations".
- **Training hours and costs** are scaled from other models. The probabilities are my judgement.
