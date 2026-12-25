# New angles: more right guesses per block, without training

**25 December 2026.** Web research, and counts on logs that already existed. No engine was started and nothing was timed. **Every gain on this page is calculated, none is measured.** Setup: Qwen3.5-9B Q4_K_M ("the 9B") in llama.cpp b13683 on the integrated graphics of a Core Ultra 7 155H with **one** 32 GB RAM stick, thinking off.

**Words.** In a *round*, a helper guesses a *block* of 7 tokens, and one pass of the 9B checks them. The helper here is DFlux by SJTU-DAI-Sys ([paper](https://arxiv.org/abs/2611.33004)). For each *place* in the block, it has 16 *candidates* with scores. *Usable tokens* are the right guesses before the first wrong one, plus one token from the 9B: 3.59 per round at the median of 20 prompts (counted, E042). A round takes about 243 ms in long texts (calculated). *Prose* means the 12 factual, summary and creative prompts. *DFlash* is the helper used before DFlux. Numbers with N and E: [ideas](../experiments/IDEAS.md) and [tests](../experiments/LEDGER.md).

## Answer first

- **Nothing here is worth a build of its own.** The best idea promises about +1.5% (0 to +3.5). All of them together, with N14 and N22, promise about +2.5% (0.5 to 5). 5% was needed.
- **The best idea can be counted within seconds:** the 9B's own predictions behind a wrong guess, which are thrown away today, get a vote on the next block. The program for the count stands below. It only needs the recording for E049.
- **If branches (N4) are built one day, the votes belong in the same patch.** Otherwise the idea ends with the count.

**Why so little?** This is how often DFlux's guess is right, if all guesses before it were right (from the counts of E042):

| Place in the block | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|
| 12 prose prompts | 74% | 69% | 65% | 73% | 67% | 61% | 70% |
| 8 code and reasoning prompts | 91% | 88% | 91% | 89% | 89% | 89% | 92% |

No single place is the weak one. Two more right guesses in 100 at every place would already bring +5% on prose. But each cheap hint tried here either speaks up too rarely or knows less than DFlux itself.

## The four questions

1. **Can guesses after the first wrong one be saved for the next round? As they stand, no.** On prose, the old guess for the first new place is right in 26% of the rounds, a fresh one in 71% (DFlash, logs of E015). At the places after it, the old ones fall to 18, 16, 14, 12 and 10%. Only what the 9B said *after* them is of some use (idea 1).
2. **Does a second pass of the helper over the uncertain places pay off? No.** It reads all weights of the helper again, however few places it fills. That takes 35-41 ms, or 14-17% of a round.
   - Suppose it repaired the first wrong guess every time the right token is among the helper's three best. It would win 0.45 tokens per prose round, about as much as it costs (DFlash, E015).
   - Suppose it only ran where the first guess is at least 90% sure and a later one is not. That is a third of the prose rounds. It would have to repair about 70% of those places just to break even. On code and reasoning, even a perfect one only breaks even.
3. **Do overlapping blocks help? Hardly.** The free form brings about +0.4%, and a real second block costs more than it brings (idea 3).
4. **Can the 9B's second choices from the last check steer the next block?** Those at the place of the wrong guess cannot: they say what else could have stood there, not what comes next ([counted before](new-angles-unused-results.md)). With six other models, they lowered the number of accepted guesses, even when only mixed in (Lee et al., below). Its choices *behind* the wrong guess can, a little (idea 1).

## Idea 1: the 9B's late predictions vote on the next block

**How it works.** (1) When the 9B checks a block, it also says what it would write after each guess behind the first wrong one, and these *late predictions* are thrown away. (2) In the next round, DFlux picks its guesses one after the other. (3) If the guess it just picked also stood in the rejected part of the last block, at the same place in the text or one beside it, the 9B has already said what it would write next, only after a slightly different text. (4) So the 9B's old scores for the 16 candidates are added to DFlux's scores, with a small weight after one equal token and a larger one after two or more. (5) The 9B still checks every guess, so the text stays the same.

*Made-up example:* DFlux guesses "a **big** house on the hill", and the 9B turns "big" into "small". The same pass also showed that the 9B would write "river" after "house on the". If DFlux now starts with "house on the" again, the old scores speak for "river" and against "hill".

**Who published it: not found in this form.** The closest work:

- [Lee et al.](https://arxiv.org/abs/2610.29210) (October 2026) tried old predictions of the large model on the first token of the next block, with another helper (EAGLE-3) and six models. **Used directly, they lowered the number of accepted guesses. Mixed in with a fixed weight, predictions after the same single token gave "no consistently positive gain".** A small trained model won 0.9-2.7% more usable tokens with them than without them (8 guesses, calculated from their Table 19). Longer matches and later places were not tested.
- [SoloSpec](https://nvlabs.github.io/SoloSpec/downloads/SoloSpec.pdf) (NVIDIA, December 2026) *trains* its helper to start from such predictions: 2-4% more accepted tokens with Qwen3.5-9B. About half of the gain came from the helper's own old guesses.
- [ReAnchor](https://arxiv.org/abs/2610.26531) (October 2026) needs no training. It starts extra blocks at rejected places: 3.46 → 3.89 accepted tokens on MT-Bench and 2.89 → 3.17 on Alpaca, with Qwen3-4B. But it uses blocks of 16, several helper blocks per round and larger checks, on an H100.
- [Oilbird](https://arxiv.org/abs/2608.03839) (August 2026) collects what the large model said behind rejected guesses and looks it up later. It was not combined with a trained helper.

**What speaks for it.** In 110 pairs of existing answers by this 9B that part at one token, its next token was the same

| right behind the different token | after one equal token | after two or more |
|---|---|---|
| 18% (101 cases) | about 60% (114) | about 92% (218) |

Lee et al. found 57-65% where at least one token before was the same. On prose, 95% of the rounds follow a wrong guess, and at 0.8 places per round a late prediction exists. DFlux is probably wrong at a third of these places. If each of these mistakes were repaired and nothing spoiled, the median would rise by 15% (9 to 20).

**What speaks against it.** At the other two thirds, DFlux is right. Following the 9B every time would *lose* 4-6%. So everything depends on the weights.

**Expected:** +1.5% usable tokens at the median (0 to +3.5), so 3.59 → 3.64 (3.59 to 3.72). Prose about +2%, code and reasoning about 0. The chance of at least +2% is 35%, of at least +5% 3%. The calculation itself gave +2.5% (1 to 3.9). The estimate is lower for two reasons: the agreement above comes from places where the 9B wavered between two tokens, and Lee et al. found no gain with fixed weights.

**Cost:** under 0.5 ms per round (95% sure). The processor looks up 16 scores at about one place per round. The 9B's scores for all 8 places are in memory after every check anyway. With N10, the 16 exact scores take 16 rows of the word table and no search. All this is from the source code, not tried. The patch would be 40-80 lines in `llama-common.dll`, so a build of its own.

**Limit, fixed now, before the recording exists:** at least +2% usable tokens at the median of the 15 prompts that did not set the weights, and no prompt type loses more than 1%. Below that, the idea ends. Above it, it is still not built alone, but only together with N4, or if ideas 1 and 3a, N14 and N22 together reach +5% on the same recording (about 7% likely).

**The count.** Save this as a file and run it in the project folder once the recording is complete. It takes seconds and starts no engine. It was tested with made-up answers only: without votes, it counts the same as `record_rounds.py`, and with votes the same as a second version written in another way.

```python
import itertools, statistics as st, numpy as np
from pathlib import Path
OWN = ("code", "factual", "summary", "creative", "reasoning")  # the weights are set on these five prompts

def logs(x):  # raw scores -> logarithms of the odds
    x = np.asarray(x, float) - np.max(x, -1, keepdims=True)
    return x - np.log(np.exp(x).sum(-1, keepdims=True))

def usable(x, one, more):  # weights of the 9B's old predictions after one equal token, and after two or more
    text, starts, total = x["answer"].tolist(), x["start"].tolist(), 0
    for i, s in enumerate(starts):
        ids, offer, picks, before = x["ids"][s - 1], logs(x["scores"][s - 1]), [], 0
        for j in range(7):
            row = offer[j][before].copy()
            if i and j:
                m, old = int(x["right"][i - 1]), x["guess"][i - 1].tolist()
                for k in (m + j, m + j + 1, m + j - 1):  # the old guess at the same place of the text, then one beside it
                    if k < 7 and old[k] == picks[-1]:
                        two = j > 1 and k > m and old[k - 1] == picks[-2]
                        late = dict(zip(x["top_ids"][i - 1][k + 1].tolist(), logs(x["top_scores"][i - 1][k + 1])))
                        row += (more if two else one) * np.array([late.get(t, min(late.values()) - 1) for t in ids[j].tolist()])
                        break
            before = int(row.argmax())
            picks.append(int(ids[j][before]))
        total += 1 + next((n for n, (a, b) in enumerate(zip(picks, text[s:s + 7])) if a != b), len(text[s:s + 7]))
    return total / len(starts)

data = {p.stem: dict(np.load(p)) for p in Path("results/recorded-rounds").glob("*.npz") if not p.stem.endswith("6bit")}
now = {n: usable(x, 0, 0) for n, x in data.items()}
grid = itertools.product((0, .1, .2, .4, .7, 1), (0, .2, .4, .7, 1, 1.5))
best = max(grid, key=lambda w: st.mean(usable(data[n], *w) / now[n] for n in OWN))
new = {n: usable(x, *best) for n, x in data.items()}
print("weights", best, "| median of the other 15 prompts", st.median(new[n] / now[n] - 1 for n in data if n not in OWN))
for kind in OWN:
    rounds = {n: len(x["start"]) for n, x in data.items() if n.split("-")[0] == kind}
    print(kind, sum(new[n] * r for n, r in rounds.items()) / sum(now[n] * r for n, r in rounds.items()) - 1)
```

- **It starts its rounds where the real ones started,** as the count of E015 did. A complete replay is not possible, because the 9B's predictions behind *other* guesses were never made.
- **It knows only the 9B's ten best tokens per place.** The engine would know the scores of all 16 candidates.

## Idea 2: the same votes decide where to branch (N4)

**How it works.** (1) N4 gives up late guesses and uses their places for second choices at early ones. (2) DFlux's odds decide which places get one. (3) With the votes, these odds know more. (4) Where the 9B's old prediction and DFlux disagree, both can get a place, so a wrong vote costs one place instead of the rest of the block. (5) The text stays the same.

- **Published:** not in this form. ReAnchor merges its extra guesses into branches. [Graft](https://arxiv.org/abs/2605.20104) replaces the least likely end of a DFlash block with tokens that the large model itself had put after the same token before. Its test with DFlash is called preliminary and uses blocks of 16: 4.39 → 4.54 accepted tokens on MT-Bench, 3.83 → 4.23 on news summaries.
- **Expected:** +0.7% (0 to +2) on top of N4, because both repair partly the same mistakes. The chance of +2% is 7%. No time beyond N4's own 5 ms.
- **Count:** on the same recording. The votes are added to DFlux's scores before `branches()` in `record_rounds.py` picks the places.
- **Limit, fixed now:** E049 is judged as planned, without votes. Only if it lands between 8% and 10% on the prose prompts, it is counted once more with the votes and the weights from idea 1, against the same limit of 10%. No weight is changed after that.

## Idea 3: overlapping blocks

**How it works.** (1) The last block already covered the first places of the new one, so these tokens were guessed twice, from two starting points. (2) The older guess knows less, but part of its mistakes are different ones. (3) **Form a** mixes its odds into the new ones with a small weight, and costs nothing. (4) **Form b** lets the helper guess a second block in the same pass, which starts one token earlier and overlaps in 6 of 7 places. (5) The text stays the same.

- **Published:** no test that simply averages overlapping blocks of such a helper was found. [D²SD](https://arxiv.org/abs/2606.04446) adds blocks from a second, trained helper: 11% more accepted tokens, but only 4% more speed.
- **Expected, form a:** +0.4% (-0.5 to +1.5) for 0 ms. In DFlash's logs, weights of 0.05-0.2 brought +0.4% on prose and -0.2 to -0.4% on code and reasoning. The median of all 20 prompts rose by 1.3%, but that is the best of 12 tried settings, so partly luck. With equal weights it fell by 6%.
- **Expected, form b:** +1.5% usable tokens (-1 to +4) for 8-10 ms, about 4% of a round, and only with patch 0001 (P9). Without it, 35-40 ms. So probably a loss. The chance of +5% in the whole is 1%.
- **Count:** an exact replay, because `ids` and `scores` hold DFlux's offer at every place of the answers. Form a mixes the offers of two starts in a row, form b those of a start and the token before it.
- **Limit, fixed now:** form a +1% at the median, no prompt type loses more than 1%, and then only as an extra line in the patch for idea 1. Form b +9%: 5% to be worth it, plus 4% for its time.

## Looked at and dropped

| Idea | Why not |
|---|---|
| Counting which token followed which (the text's own statistics, N22) | **An early warning for N22:** on DFlash's logs, it changed the usable tokens by -0.3% on the 15 prompts that did not set the weights. That does not replace N22's own count: these logs hold three candidates instead of 16 and only the answers, not the texts to be summarised |
| The same with the 9B's ten best tokens at each earlier place, as in Graft | 0.0% on the other prose prompts, -0.2% on code and reasoning, counted in the same way |
| The 9B's own small extra layer (MTP) as a judge for the first guess | +1.2% on prose for about 7 ms, so a loss. Counted on 159 starts that both helpers share |
| Leaving out the helper where the 9B has already said what comes | Right behind a different token, its old prediction holds in only 18% of cases |
| A more careful 4-bit rounding of DFlux, same size | It removes about 10% of the rounding error (calculated on samples of DFlux's weights), so about +0.3% (0 to +1). For another DFlash2 helper, [its makers counted](https://huggingface.co/LiquidAI/LFM3-1.7B-DFlash2-GGUF) 4.12 accepted guesses with both 4-bit formats, 4.33 with 8 bits and 4.33 uncompressed |
| More bits for DFlux | One more bit is 136 MB, about 5 ms or 2% of a round, for 2-3% more usable tokens. 8 bits cost about 20 ms |
| Longer blocks than a helper was trained for | [Wu](https://arxiv.org/abs/2608.30427) (AMD) tried 24 instead of 16 without training: slower in every case, for example 3.0x instead of 6.6x |
| Guessing while the 9B still checks | [PaPaSpec](https://arxiv.org/abs/2611.37439) needs training, and its main results use two GPUs. Here, both models would share one RAM stick |
| Keeping tokens behind a corrected one | [ReTree](https://arxiv.org/abs/2612.26034) does that without training, but it changes the text. Not allowed here |
| Showing the helper example texts first | With DFlash, usable tokens on prose fall from 2.89 in the first quarter of an answer to 2.53 in the last. So more text before it does not seem to help |
| **Everything that needs training** | [ReTrace](https://arxiv.org/abs/2608.29748) +7% accepted tokens, [Carryover](https://arxiv.org/abs/2609.14717) 3.45 → 3.77 on MT-Bench, [DFlow](https://arxiv.org/abs/2609.06498) 3.39 → 3.80, [XPress](https://arxiv.org/abs/2608.02438) 3.18 → 4.38. Other models, blocks of 16 as a rule. No weights for this 9B were found. That is the field of N5 and N12 |

## How the figures were calculated

- **Rounds:** the logs of E015, with DFlash, 20 prompts, 256 tokens per answer and the helper's three best guesses for each place.
- **DFlux:** no such log exists yet. In DFlash's rounds, wrong guesses were repaired at random until the hit rates matched DFlux's. That gives 3.48 usable tokens at the median, 3.59 were counted. The late predictions were not in the logs either, so their hit rates come from the pairs of answers.
- **With hit rates as in the pairs,** idea 1 brings +3.9% at the median (1.8 to 5.5). With rates 20% lower +2.5% (0.9 to 3.9), with 40% lower +1.2% (0.1 to 2.4). A second calculation with DFlash's own odds gave +2.4, +1.8 and +0.8%.
- **Second pass:** at least one guess before the wrong one has to be right, because otherwise the helper knows nothing new.

## Not verified

- **None of the ideas has run in an engine.** The recording with DFlux does not exist yet.
- **The samples are small:** 110 pairs of answers, partly from the same prompts. The guesses of a helper are less plausible than the 9B's own second choices, so the real agreement is probably lower.
- **The papers were read as web pages or as extracted text, several of them only through automatic summaries.** Check a figure in the paper before quoting it.
- **"Not found" means:** not in 14 web searches and 22 pages on 25 December 2026, nor in the earlier reports here.
