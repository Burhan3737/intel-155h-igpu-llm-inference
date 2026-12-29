# The second held-out set

The final check is made on the first held-out prompts. Every change after it needs prompts that nobody has seen, so a second set is drawn before the first one is opened (`experiments\RULES.md`, "Before presenting any result", point 7).

**Do not look up these prompts while tuning.** This file names them only by ID and hash.

## The rule

Written before the draw. Script: `research\second_set.py`, which reuses the code of `research\select_prompts.py` (first draw, [prompt-selection.md](prompt-selection.md)) and `research\more_prompts.py` (100 further prompts, seed 112).

**Size:** 20 prompts, 4 per type (code, factual, summary, creative, reasoning). Of each type, one is written for this project (`<type>.txt`) and three are drawn (`<type>-2.txt` to `<type>-4.txt`). The next three in the order of the draw are reserves. All files belong in `research\second-set\held-out\`, which git ignores.

**Seed:** 229.

**Random numbers:** `random.Random(229)` gives every prompt of every source one number, in file order and before any filter: first all of Spec-Bench, then vicuna_bench, then MBPP.

**Sources per type, in this order** (the files and pinned versions of `more_prompts.py`). A later source is used only when the earlier ones have no prompt left. Within a source, the lowest numbers come first.

| Type | First | Then | Then |
|---|---|---|---|
| code | Spec-Bench `coding` | vicuna_bench `coding` | MBPP (sanitized) |
| factual | Spec-Bench `stem`, `humanities` | vicuna_bench `generic`, `knowledge`, `common-sense` | |
| summary | Spec-Bench `summarization` | | |
| creative | Spec-Bench `writing`, `roleplay` | vicuna_bench `writing`, `roleplay` | |
| reasoning | Spec-Bench `reasoning`, `math`, `math_reasoning` | | |

**Left out,** by source and ID and by the hash of the file:

- all 50 prompts of the first draw (tuning, held out and reserve);
- every prompt listed in `results\feasibility\more-prompts.json`: the 100, the one that replaced a short answer, and the unused reserves (one exception below);
- every prompt file in `bench\prompts\` and `bench-next\prompts\`, tuning and held out, and every hash in `results\withheld-sha256.txt`.

**One exception, added after counting what is left and before anything was drawn:** with all listed prompts left out, no creative prompt remains in any source. So for a type with fewer than 6 prompts left, the reserves in `more-prompts.json` that no model was ever asked (no answer in any pass) may be drawn. This applies to creative only. No other source was added.

**Duplicates:** as in the first draw, two prompts count as the same if they share at least half of their three-word sequences. A prompt is skipped if it matches one of the prompts left out above, one of the five own prompts of this set, or one drawn before it.

**Filters:** those of the first draw (missing material, current events, not English, more than 6,000 characters), unchanged.

**Summary length:** the first draw took only articles of 554 to 922 words. That rule stays if at least 6 articles (three places and three reserves) are left that pass it, the other filters and the duplicate check. Otherwise it is dropped for all summaries, as in `more_prompts.py`.

**Reserves** are used only if an answer has fewer than 100 tokens, as in the first draw: the next unused reserve of that type takes the place. Nothing else is ever swapped. The text of a drawn prompt stays as published, UTF-8 with one line break at the end.

## Differences from the first set

- **Code does not come from Spec-Bench,** because the first draw used all ten of its coding prompts. vicuna_bench has none left either, so all six drawn code prompts (three places and three reserves) come from MBPP, which asks for short single functions.
- Factual and creative prompts may come from vicuna_bench, for the same reason: Spec-Bench has few or none left.
- **Creative prompts are unused reserves of the 100 further prompts.** Their IDs and hashes were already listed, but no model was asked them.
- **Summaries have no length rule.** Only 4 articles of 554 to 922 words were left, fewer than the 6 needed, so their lengths vary more.
- Three reserves per type instead of four.
- The five own prompts are new, on other subjects, and were written for this set. The summary article among them is invented.
- All sources are public. The developers of the DFlash draft name GSM8K, MT-bench and MBPP as test sets of theirs, and vicuna_bench is by the authors of MT-bench. So the own prompts are reported separately, as with the first set.

## Result of the draw

Drawn once, with `python -I -B research\second_set.py draw`. Place 0 is the own prompt. Each hash covers the whole file; for a reserve it is the hash the file would have.

Left before drawing, after all exclusions, filters and the duplicate check: code 350, factual 8, summary 31, creative 7, reasoning 60.

| Type | Place | File | Source | ID | Words | SHA-256 |
|---|---|---|---|---|---|---|
| code | 0 | code.txt | own | - | 56 | `9981a42b2b8d580ff272af1045974806753ba83558900bb02504356714106d7d` |
| code | 1 | code-2.txt | mbpp | 805 | 19 | `0f398eb143eb10c2fd393da229d9beddfa2e1b394420572d6cbfd69a32981e24` |
| code | 2 | code-3.txt | mbpp | 433 | 18 | `38b13d257067fdb8fa7bd18e59abd493914a61f159f5e808aad72c5fb3e3bf7f` |
| code | 3 | code-4.txt | mbpp | 786 | 16 | `26ad6f9cc8e5ea9ea19d74bfaddf4c2c433344aab47105abfa1cfe926c831c8a` |
| code | 4 | reserve | mbpp | 430 | 10 | `5e9a385a6e0a2fe9f8275875ee2950b99ea236c881030d46b7c83aa2fbd7831e` |
| code | 5 | reserve | mbpp | 567 | 13 | `6909c977a65cea917a4d1dc47ab136980bcc5882ecd6e48f44005c19eec1a2c3` |
| code | 6 | reserve | mbpp | 264 | 11 | `c58ad829488984f29782b0f648cafa0132019561b9d006cd24fc66fae09a2444` |
| factual | 0 | factual.txt | own | - | 60 | `8ca548a2ddaee05b31a281642a9319b45bcb1c2382f14c5d0e2a5ef477e96588` |
| factual | 1 | factual-2.txt | vicuna_bench | 17 | 17 | `99d33c85c84cc06b2944caa90d8c34be5bf61f42ee02f4e8b1a6e7dabba34d19` |
| factual | 2 | factual-3.txt | vicuna_bench | 32 | 23 | `0cdbf79a46d469fe60e2e38033c47b6bfb29efdae94cf76975dd64e6dd9604d2` |
| factual | 3 | factual-4.txt | vicuna_bench | 12 | 14 | `b6256e4b730ce1c784a164210ff225368c613076afd2316039bb68ee2913b980` |
| factual | 4 | reserve | vicuna_bench | 7 | 8 | `50dba63c50499a93b8f721c5dc23a905987ee9aaec9c8193f9f19041ed4752d7` |
| factual | 5 | reserve | vicuna_bench | 20 | 17 | `3bbab78b9a622c2df3119f2a7d2f0165020a8dc2247aaf0dd08e718bddc8b0c2` |
| factual | 6 | reserve | vicuna_bench | 16 | 17 | `9fb831c924cc1369e9d75f9cfd9438ec68b6668ea76e9f371368a4969156d2a8` |
| summary | 0 | summary.txt | own | - | 734 | `549433a44279c10907e571b042e4035981ea107d3ebb837eff325ed88caa6db2` |
| summary | 1 | summary-2.txt | spec_bench | 291 | 258 | `3919d0b20c9148d3710ad8873eca09b540b2adaef87e6be48252ca579a3be36a` |
| summary | 2 | summary-3.txt | spec_bench | 260 | 687 | `1c70887d00138abbb7cf49416ca6b6b5723bb266b050462359390e48e1801124` |
| summary | 3 | summary-4.txt | spec_bench | 241 | 531 | `d450eff8de1f3e37534310b17a0a39a459f42d686b857e47c1ed02f8d593021d` |
| summary | 4 | reserve | spec_bench | 281 | 533 | `bbfb4e851be8c4445522b3d841ca71b55fa426f2fd50f1979dadd20ad37ba1d7` |
| summary | 5 | reserve | spec_bench | 263 | 416 | `ee66c8f8513e267df6ed2c2b08b7dc1d57dbc68324096d63092170c9fb16abac` |
| summary | 6 | reserve | spec_bench | 259 | 209 | `c1c03c8f04d78d8a400471072675fdb1562bc8c1bfe67d5cc8d6cba4bcfeb5c7` |
| creative | 0 | creative.txt | own | - | 46 | `24174300deaa6342670d6529e853741f95a4d6bb3b054845b7dd2962147fdf23` |
| creative | 1 | creative-2.txt | vicuna_bench | 76 | 15 | `31048b05a47af1fc09743ba28c7f3dbf29bbe6f552c960dcaf6426ba9ab2bb4c` |
| creative | 2 | creative-3.txt | vicuna_bench | 24 | 14 | `e8195306a99d1773fef7c9ad9ce3b4c32a1dcc2d71f40e5e8b7999ebfa089f0f` |
| creative | 3 | creative-4.txt | vicuna_bench | 72 | 24 | `66ad55e4d23635c954faa32127f682cc7e69ba71c781c959997b6bdb4f7d7f58` |
| creative | 4 | reserve | vicuna_bench | 25 | 18 | `c16733ab4c1654ac2c1964f2e8e44fe6d6a0fe3bf7d43cd0a996afe0ce599a7a` |
| creative | 5 | reserve | vicuna_bench | 29 | 19 | `79f4d94475e73a845a06273d5a217fef494d847ea5cc98fbc99cf2500e6e73a3` |
| creative | 6 | reserve | vicuna_bench | 80 | 13 | `4631a2b1dda97b449299c3499287051f45980dfe28700ff51bc1a18bee5f2033` |
| reasoning | 0 | reasoning.txt | own | - | 77 | `b0073f907717078770ea0962431a32d4ca65c5eeecc37fe31a23bb0558a0e85e` |
| reasoning | 1 | reasoning-2.txt | spec_bench | 425 | 60 | `cc0408368a0c246e8d21c846938c48632f9d46c87de092f72271e66982ca2d5d` |
| reasoning | 2 | reasoning-3.txt | spec_bench | 417 | 30 | `f3f2137109aa26bd4b869d3e3990144da0b71e2865a488f224e1427d8473cb82` |
| reasoning | 3 | reasoning-4.txt | spec_bench | 465 | 31 | `e8be5a02830fe9845f36bc5e952754596dadb6a4d804825a7074f458a7dd35b1` |
| reasoning | 4 | reserve | spec_bench | 444 | 20 | `d9712ccce4abd1fad2c95eefe0749f6ac8588e9ac13690256f7cf21f3db914ad` |
| reasoning | 5 | reserve | spec_bench | 463 | 37 | `735c45891fdac55e6808f819afcb773a81ae9e34779aea7ccf38d20365daa9dd` |
| reasoning | 6 | reserve | spec_bench | 422 | 62 | `2e43c76afccbaea33bde2bf3488a14b6d6caa82fbae9d414f7d8be8b376fd764` |

`python -I -B research\second_set.py check` draws again in memory and compares these hashes with the table and the files.

## Still open

**The length check.** No engine has been started on these prompts, so it is not known whether every answer reaches 100 tokens. It has to be done with `server-default` before the set is used, looking at token counts only.
