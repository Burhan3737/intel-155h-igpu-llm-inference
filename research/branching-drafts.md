# Branching drafts: what they would take for our model, and whether to build them

## Plan for up to 15 places with DFlux (N25)

**Written on 25 December 2026, 09:58 (UTC-5), before any line of the patch.** From the source of b13683 and the open pull requests. Nothing was built or timed, and every figure is calculated unless marked. The words are explained in the older part below.

**Stopped on 26 December 2026, 14:30 (E145):** with each way in blocks of its own, branches wrote only 3.2% more tokens per second, and 5% was needed. The RAM was in its fast state for both ways. The server part is not compiled. **State on 26 December 2026, 11:00: the two DLLs are built and passed their tests, and the server part `0011` is written, but not compiled.** In a small program (E141), branches gave 19.7% more usable tokens per round and 15.7% more tokens per second. A review lowers the second figure to about 10% (5-15) for whole answers of a server, and E145 tests that. The branches had waited because of the price of a token above 8. With the new GPU program P12 (patch `0014`, which replaces `0013`), it is 1.86 ms in single passes on the hot laptop (E128; 2.8 allowed). Before that, it was 10.6 ms with the shape that is best for 8 tokens (E104) and 4.3 ms with the best one for 16 (E120), both on the cool laptop. `0009` and `0010` in `engines\patches\branches\` were built on 26 December; `0012` is written, but never compiled. The rules are in `rules.py`. The server part, `0011`, is explained in the next section.

**Nothing in the source rules it out. But 8 more tokens in a pass are not free in bytes:** they move about 120-210 MB more per round, with or without branches. The low figure assumes that half of the intermediate results stay in the GPU's cache, the high one that nothing does ([round-anatomy.md](round-anatomy.md), section 9: up to 34 MB per token). **A limit of 50 MB cannot be met by any design.** At the 20.3 GB/s of the hot laptop, that is 6-10 ms per round, or 0.7-1.3 ms for each token above 8, of the 2.1 ms that E103 allows. The branches themselves add less than 1 MB. In `results\heat\budget.md`, 2.67x becomes about 2.6x, and 3.01x about 2.9x.

| Part | Where | What changes |
|---|---|---|
| Choosing the places | `common` | DFlux offers 16 candidates for each of its 7 places, scored after each candidate of the place before. The 7, 11 or 15 most likely paths are taken, as in `more_branches.py`. No extra pass |
| Order of the guesses | `common` | Depth first, the likeliest continuation first. Then most guesses follow their parent directly, and little has to be repeated |
| Attention (8 layers) | `llama.dll` | Every guess names its parent. The mask shows it only its ancestors, and its position is its depth. From #35096, extended to positions in four parts |
| Short mix (24 layers) | both DLLs | A new GPU program reads the three ancestors of each token through a list. It also drops two copies, which saves up to 60 MB per round. That is counted above |
| Running state (24 layers) | both DLLs | The GPU program gets a list of steps. After the last known token, it keeps a second copy of the 8 numbers of each worker. At a new branch, it goes back to them and repeats the ancestors. With 15 places, a round goes back 3.9 times and repeats 9.7 updates (counted on the recording of E049), about 0.7 ms |
| Undoing | `llama.dll` | The memory notes which guesses were accepted, and the next pass replays exactly these. Rejected cells of the attention memory are removed |
| Accepting, DFlux's memory | `common`, server | Follows the 9B's tokens through the tree. DFlux gets only the states of the accepted path |

- **Switch:** `LLAMA_BRANCHES=1`, and the existing option `--spec-draft-n-max` sets the places (7, 11 or 15). Without the switch, 15 is cut to 7 as today.
- **With the other patches:** 0001 is needed (`GGML_VK_MMV_MAX_COLS=16`). Without it, a pass of 16 takes about 3.5 times as long as a pass of 1 (E020). 0002 stays as it is; E107 chooses the shape. 0003 gets a variant with the list. 0004 to 0008 need no change, because only accepted guesses get scores. The new patch for `llama.dll` must apply with and without them.
- **Safety:** an engine without the matching GPU program would ignore the list and write wrong text. So `llama.dll` asks the backend first and refuses.
- **Smallest version that can be timed:** `ggml-vulkan.dll` and `llama.dll`, which the project can already build, plus a Python driver like `record_rounds.py`, which chooses the places and accepts. It times whole rounds and whole answers, with a chain of 7 as the control in the same program. The server comes second: then `llama-common.dll`, the server and its library have to be built together, because their data structures must match.
- **Order:** the test, `0009` (GPU), `0010` (`llama.dll`), `0011` (common and server), `0012` (processor version, only for the test).

**What could still spoil it:** whether the GPU's compiler keeps the second copy in registers (if not, about 1.6 ms for each way back, so about 6 ms per round); how much of the traffic the cache absorbs (E109 shows it); and the usable tokens themselves (E117).

## The server part (patch 0011) and its test plan

**Written on 26 December 2026, checked by reading only. Not compiled, not tested, not measured.** It gets compiled only after E145 has passed: each way alone for a whole block, and the reading back of the texts.

**Which files it needs.** `llama-server.exe` is only a small starter and stays official. The code is in `llama-server-impl.dll` and `llama-common.dll`. Both must be ours and from one build, because C++ data structures cross the border between them. The build step is `build.py server`. It leaves out the web page and HTTPS, so nothing is downloaded and no test loses anything. The result goes into a folder of its own, `llama.cpp-b13683-branches-server`: the tested folder `llama.cpp-b13683-branches` (`0001` to `0010` and `0014`) with these two DLLs.

**What changes** (265 new lines, 6 removed; about a quarter of the new ones are remarks or empty)

| Step | Where | Change |
|---|---|---|
| 1. Build the tree | `common\speculative.cpp`, `draft_branches()` | A priority queue takes the likeliest paths through the 16 candidates of each place, softmax over 16, then depth first with the likeliest follower first. The same rules as `choose()` and `in_order()` in `rules.py` |
| 2. Hand over the parents | the same file and `speculative.h` | Two new functions: `common_speculative_get_parents()` for the parents of the last draft, and `common_speculative_process_path()`, which gives DFlux the states of chosen rows at their real places |
| 3. Send the pass | `tools\server\server-context.cpp`, `decode()` | `llama_batch_ext_set_parent()` for every row. The usual hand-over of all rows to the helper is left out. If the pass has to be split, the request ends with an error |
| 4. Accept | same file, `server_accept_path()` | Sample row 0, look for a guess with this token that follows it, go on from its row, and stop where there is none |
| 5. Keep one path | same file, `keep_path()` | `llama_memory_seq_commit_path()` for the 9B, the hand-over of the accepted rows and `seq_rm()` for the helper. All of it before the tokens are sent, because the last one can end the answer and free the slot |

**Settings**

- `LLAMA_BRANCHES=1` is the switch, the same as in `0010`. Without it, the list of parents stays empty, and each new place in the code is one check of that empty list.
- `--spec-draft-n-max 15` sets the places. It already gives the 9B room to undo 15 tokens, while DFlux stays at its 7 guesses.
- `LLAMA_BRANCHES_WORTH`, 0.32 by default: if guesses 8 to 15 together are expected to bring fewer usable tokens, only the first 7 are sent ([new-angles-places.md](new-angles-places.md)).
- **Proof in the log:** `guesses with branches in use: up to 15 per pass`. `LLAMA_BRANCHES=1 changes nothing` names the conditions, one of which is not met.

**When it falls back to the chain:** a temperature above 0, more than one slot, or room for fewer than 8 more guesses in the answer or the context. With room for 8 to 14, the tree gets that many places. This avoids a trap: `common_speculative_draft()` cuts a draft that is too long, and that could separate a guess from its parent.

**Same text as the 9B at temperature 0:** every accepted token is the 9B's own choice in the row of its ancestors. Only near-ties can differ, because a pass of 16 rounds differently from a pass of 8, as with every helper.

**The lost overlap.** Today, DFlux takes over the states while the processor still looks for the best tokens. With a tree, it has to wait until the path is known. That can make a round up to about 3.5 ms longer (estimated).

- **Built in, because it costs nothing:** if only 7 guesses are sent and they form a plain chain, they go without parents, so they take the usual way with the overlap.
- **Not built, small gain:** once the path has reached a guess that nothing follows, it is complete, so DFlux could start before the last look for a token. That saves one look, about 0.8 ms, and only in such rounds (estimated).
- **Not cheap:** handing over all 16 rows at once and dropping the wrong ones later. DFlux's memory holds one row per place in the text, and the place is part of the stored numbers, so two guesses for the same place would need a second sequence. It would also take over 8 more rows per round.

**Other limits:** `-b` and `-ub` of at least 16, no other draft type beside it, no `--spec-draft-p-min`. The accepted share of guesses (`draft_n_accepted` / `draft_n`) falls, because more guesses are sent. So compare usable tokens per round instead, which the harness works out from accepted guesses and written tokens alone.

### Tests before the first use in the harness

**The program for these tests is not written yet.** It has to send token ids to `/completion` (`return_tokens`, temperature 0, `cache_prompt: false`) and compare tokens, not words. It needs about 45 minutes of a laptop that may be busy (estimated). "Off" is the new folder without the switch and with 7 guesses, "on" the new folder with it and 15.

| | Test | It passes if |
|---|---|---|
| 1 | **Off against the official server:** all 20 prompts, the new folder against `llama.cpp-b13683-branches`, which has the official server and the same other DLLs | Every token, `draft_n` and `draft_n_accepted` are the same. No exception for near-ties, because the graphics unit does the same work |
| 2 | **`LLAMA_BRANCHES=1` with 7 guesses** | The log says `changes nothing`. The same texts as off, except after near-ties (0.32) |
| 3 | **On against `branch_rounds.py`:** the same 20 prompts and 256 tokens as its saved texts | The log says `in use`. Texts part only at near-ties, and usable tokens per round are within 2% of 4.48 at the median. Reasons for small differences: the server reads the prompt in other portions, and its last rounds have fewer places |
| 4 | **The two ends of the limit:** `LLAMA_BRANCHES_WORTH=0` and `99`, 5 prompts | The same texts as in test 3, except after near-ties. With 99, `draft_n` is never above 7 per round |
| 5 | **Token probabilities:** `n_probs: 1`, 5 prompts | Each token is the likeliest one in its own list. Otherwise the server reads another row than the one that it accepted |
| 6 | **Cancelling:** close the connection after 1, 2, 3, 5, 10, 20 and 50 tokens. After each, send another prompt, then the first one again in full | Both texts are the same as in a fresh server. The log has no error |
| 7 | **Two requests:** one after the other, in both orders, and the second one sent while the first still writes | Each text is the same as alone |
| 8 | **Length:** at most 1, 2, 7, 8, 9, 10, 15, 16, 17 and 18 tokens | Exactly so many tokens, and always the beginning of the long text (near-ties as above) |
| 9 | **Context full:** `-c 512`, a prompt of about 400 tokens, no limit for the answer | The answer ends for the same reason and with the same number of tokens as off. The log has no error, and the next request works |
| 10 | **End of the text inside a branch:** the ten questions and at least 20 more short ones, without a limit | Each answer ends with the end token and without anything after it. In at least 5 of them, the end token was a guess of the tree. The server's debug output then says `the text ends at a guess with branches`; without at least 5 such lines, the test proves nothing |
| 11 | **Prompt cache on:** a second question in the same chat after tests 6, 9 and 10 | The same text as off with the cache on. The harness runs with the cache off, which all other tests use |
| 12 | **Temperature 0.7 with a fixed seed**, then temperature 0 | No error, `draft_n` at most 7 per round in the first one, and the second one as in test 3 |
| 13 | **Can the comparison fail?** Change one token in a saved text | The program reports it |

Test 3 is also the first one in which DFlux reads the states of a tree directly from the graphics unit's memory. `branch_rounds.py` sends them through main memory.

### Checked before the first compile

**The server part:**

- `0011` can be applied to the untouched source, alone, after `0010`, and after `0004` to `0008` and `0010`.
- A copy of `draft_branches()` and `server_accept_path()` in Python, line by line, gives the same trees and paths as `rules.py` for 1,500 made-up tables of scores. That checks the method, not the C++ code.
- The new build step was tried without a compiler: copying and patching the source, and comparing the functions of the DLLs, with the official files in the place of new ones.

**The two DLLs:**

- `0009` and `0010` can be applied after `0001` to `0003`, `0014` and `0004` (tried on copies of the files). Reading them against `0014` showed no conflict: `0014` changes the matrix steps, `0009` the short mix and the running state.
- The tests without an engine pass: `rules.py`, `test_branches.py check`, `branch_rounds.py check`.

**What the first tests do not cover**

- **P12 and branches together, with a small model.** The 0.8B model's matrices are too small for P12. Only `test_branches.py engine --big` runs both, so it is required before anything is timed.
- **The small word table (N10) with branches,** and the helper: `test_branches.py` has neither. `branch_rounds.py count` is the first test with both. It notices a wrong pass only by its text.
- **Merged GPU steps:** `nodes` tests the short mix merged with its SiLU and the running state merged with its copy. All others are tested only as part of whole passes.
- **Registers:** no test says whether the second copy of the running state stays in them. A loss would show only as time, about 6 ms per round.

### Order of the tests

Each step stops the rest if it fails. All minutes are estimates, except for the build of P12 (5 minutes), and leave out waiting for a quiet laptop. The two builds need the consent that `build.py` asks for.

| | Command | Minutes | Shows |
|---|---|---|---|
| 1 | `python -I -B engines\patches\branches\build.py check` | 1 | All patches still fit |
| 2 | `python -I -B engines\patches\branches\build.py trees --approved` | 5-7 | `ggml-vulkan.dll` compiles |
| 3 | `python -I -B engines\patches\branches\test_branches.py nodes --engine llama.cpp-b13683-shared-trees` | 1 | The two new GPU programs alone |
| 4 | `python -B engines\patches\check_shared.py --engine llama.cpp-b13683-shared-trees` | 3-20 | P12 is unchanged in the new DLL |
| 5 | `python -I -B engines\patches\branches\build.py llama --approved` | 6 | `llama.dll` compiles. It also holds the patches for N19 (0005 to 0008), switched off in all tests of the branches. If one of these four does not compile: `build.py llama-short` |
| 6 | `python -I -B engines\patches\branches\test_branches.py engine`, then `engine --big` | 1 + 3 | Attention, positions, running state and undoing: every row against a plain chain. After a fault: `--plain`, or the processor version (`build.py cpu`, 5 minutes) |
| 7 | `python -I -B research\branch_rounds.py count --prompts 5`, then all 20 | 6 + 20 | Same texts, usable tokens per round. The laptop may be busy |
| 8 | `python -I -B research\branch_rounds.py timed` | 25 | Time per round and speed against the chain, on the hot laptop. A diagnosis, not a result |
| 9 | Only if E145 passes (`branch_rounds.py blocks` and the reading back): `python -I -B engines\patches\branches\build.py server --approved`, then the 13 tests above | 15-30 (a guess) + 45 | The server compiles and writes the same texts as in step 7 |
| 10 | `check_shared.py official` and `states` with the new DLL, the ten questions, then whole answers in the harness | the plan of that session | The first result that counts |

## The design for 7 places, 24 December 2026

**Final version, 24 December 2026, 09:23. Result of the count in section 5 added at 12:05.** A design on paper: read from the source of llama.cpp b13683, open pull requests and papers. Nothing was built. The token counts come from the logged rounds of tests E011 and E015. **All costs are calculated or estimated, none is timed.**

## Answer first

**Don't build it now.** The count on 12 prose prompts missed its limit: +9.9% after costs, and 10% was needed (section 5). At the median of all 20 tuning prompts, branches would turn 2.15x into 2.29x (calculated).

- **What is left after the costs on our own prompts:** about +6 to +7% on the factual prompt, +9 to +10% on the summary and +12 to +13% on the creative one. Code and reasoning gain nothing. The calculated median of our five prompts rises from 1.92x to 2.03-2.06x, far from 3x.
- **Copying the running state is not the obstacle.** I had assumed so, and it was wrong: the state (50 MB) does not have to be copied for each branch. Kept inside the GPU, all branches of a round together cost about 1-2% of its time.
- **The real reasons to wait:** about 1,300 lines of code for +6.8% at the median of the 20 prompts, a gain smaller than the differences we saw between two identical runs (up to 18% per prompt type), and other tests that may still change the engine it would be built into.

**Take it up again only if** everything cheaper is done and about 7% is still missing. Then check the 5 ms per round first: at 4 ms, the count would have passed.

**Words used here**

- **Pass:** one run through the 9B. **Round:** guess 7 tokens, then check them in one pass of 8 tokens. It takes 243.6 ms on the cool laptop, as long as 1.49 plain tokens.
- **Usable tokens:** accepted guesses per round, plus the one token that the 9B adds itself.
- **Branching draft, or tree:** the 7 guesses are not one chain. Some are second choices for the same place, each with its own continuation. A **branch end** is a guess that nothing follows.
- **Running state:** 24 of the 32 layers do not look back at earlier tokens. They carry a summary along that changes with every token, and only its latest version is kept. (The layer type is called Gated DeltaNet.) After a wrong guess, that summary is wrong too.

## 1. What is left of the gain

7 places, chosen by the draft's own odds, against today's chain of 7:

| Prompt | Rounds | Usable tokens | Gain before costs | 90% range from the luck of the rounds | Branch ends per round |
|---|---|---|---|---|---|
| Code | 46 | 5.52 → 5.59 | +1.2% | 0 to +3% | 1.4 |
| Factual | 89 | 2.85 → 3.08 | +7.9% | +3 to +14% | 3.6 |
| Summary | 93 | 2.73 → 3.04 | +11.4% | +7 to +16% | 3.2 |
| Creative | 125 | 2.04 → 2.33 | +14.1% | +10 to +19% | 3.9 |
| Reasoning | 41 | 6.20 → 6.22 | +0.4% | -2 to +2% | 1.6 |

There are four ways to handle the state. The first is the one to build:

| Way | New GPU code | Extra time per round | Factual | Summary | Creative | Median of the five |
|---|---|---|---|---|---|---|
| **A. The state before the guesses stays inside the GPU** | About 30 lines | 2-5 ms (estimated) | +5.7 to +7.0% | +9.2 to +10.5% | +11.8 to +13.2% | **2.03-2.06x** |
| B. A formula that checks all branches with ordinary matrix steps | None | 7-13 ms (estimated) | +2.4 to +4.9% | +5.8 to +8.3% | +8.3 to +10.9% | 1.97-2.01x |
| C. A full copy for every extra branch | About 30 lines | 9-12 ms (calculated) | +3.4% | +7.4% | +8.8% | 1.99x |
| D. A full state for every branch end, with today's GPU program | None | 15-18 ms (calculated) | +1.0% | +4.9% | +6.1% | 1.94x |

`python -B results\drafting-ideas\analyse.py branches` prints both tables.

## 2. What must change in llama.cpp b13683

| Part | Today | Needed | Where it comes from |
|---|---|---|---|
| **Drafting** | Takes the first choice at each of the 7 places ([`draft()`][draft]) | Pick the 7 most likely places among the candidates, which are already there. No extra pass | New, about 60 lines |
| **Batching** | Every token follows the one before | Every guess names its parent. All 8 tokens stay in one pass | Pull request #35096 |
| **Checking, 8 full-attention layers** | Each token sees all earlier ones | Each token sees only its own ancestors, and its position is its depth in the tree | #35096. Our model stores each position in four parts, the patch expects one: about 10 lines |
| **Checking, 24 state layers: short mix** of each token with the three before it | One shared row of tokens | Each token collects its own three ancestors | Pattern in #35096, about 20 lines |
| **Checking, 24 state layers: running state** | One loop, token after token ([GPU program][gdn]) | At a new branch, go back to the state before the guesses and repeat the updates of the ancestors | New: about 30 lines for the GPU, 40 for the CPU version and the checks |
| **Accepting** | Compares guess by guess | Follows the 9B's tokens through the tree | #35095 and #35096 |
| **Undoing** | Keeps the first guesses, up to the first wrong one ([`seq_rm`][seqrm]) | Keeps any path through the tree | Attention layers: #35096. State layers: new, about 60 lines |
| **DFlash's own memory** | Takes over the 9B's inner state for the first tokens | Only for the accepted path, after the check | #35096 |
| **Tests** | | Every token of a tree must get the same result as in a plain chain, on CPU and GPU | Pattern in #35096, about 100 lines |

That makes about 300 new lines (estimated), plus roughly 1,000 from the pull request.

**Why undoing is cheap.** b13683 does not save states between guesses. It keeps one state plus the inputs of the last pass, and the next pass [replays][replay] the inputs of the accepted guesses. Today those are the first few. For a tree, a list has to say which ones.

**Two traps**

- The GPU step for the state already uses all [10 inputs that llama.cpp allows][maxsrc], so the parents cannot be an extra input, as they are in the pull request. They fit into the existing list `n_rep`.
- **The official version cannot do this without a patch.** Its interface allows several chains, but only of equal length and with shared guesses repeated. Two chains of 3 guesses gain only about 2% at the median.

## 3. What can be reused, and who wrote it

- **[ArshM17-NV][arsh]:** four open pull requests from 18 December 2026, without any review yet. The author states that Codex, an AI tool, helped.
  - [#35095][p95] shares the accepting code between all helpers. [#35096][p96] adds the tree itself, on the CPU: parents, attention, undoing, tests. [#35097][p97] (draft) adds the CUDA program, and [#35098][p98] (draft) saves repeated work per round.
  - They were made for another model with a running state, Nemotron-H. I found nothing for Qwen3.5 or Vulkan, there or elsewhere in the project.
  - **#35096 fits our version:** in a dry run, all its changes to nine of its 46 files found their place in b13683. That does not prove that it compiles. Its trained tree helper is not needed, because DFlash's odds place our guesses.
- **[am17an][p31669]:** the replay of inputs, merged on 23 November 2026 and part of b13683.
- **[DDTree][ddtree]** (Liran Ringel and Yaniv Romano): placing guesses by DFlash's own odds.
- **[TreeWY][treewy]** (Sneha Murthy Ghantasala): the formula for way B.
- **[DForkTree][dfork]** (Zhicheng Zheng and others, open code): branches for the same 9B with the same draft. A tree of 32 guesses was 19-21% better than a chain of 24, in tokens and in speed, on an RTX 5090. It gives no figures for 7 guesses.

**How much arrived as speed elsewhere:** in ArshM17-NV's own test, 11.7% more tokens per round gave 6.6% more speed than another helper without branches. The author of TreeWY writes that trees are not a speed gain yet. [LumoTree][lumo] (Zhiyuan Ma) was 8-12% faster than a chain of 5 guesses on recorded requests, but 4% slower in a small live test.

## 4. The running state: size and price

- **Size:** 24 layers x 32 heads x 128 x 128 numbers x 4 bytes = **50.3 MB**. With the stored inputs of the last pass it is 63.8 MB, the 60.8 MiB in llama.cpp's log.
- **A full copy** reads and writes 63.8 MB: about **4.1 ms**, at the 31.1 GB/s with which the 9B reads its weights here. Prose has 2.2-2.9 extra branches per round, so copies would cost **9-12 ms, or 4-5% of a round**.
- **Way A needs no copy.** On our GPU, each worker holds only 8 numbers of the state. It can keep a second set of 8, the state before the guesses, and start every branch from there. Repeating 4-5 updates per round is far less than 1 ms of computing.
- **What way A still costs:** 1.1 ms for the separate rows of the short mix, and about three small extra steps in each of the 24 layers. At the 16 µs per step that the author of yoga-ai measured on this chip (E031), that is 1.2 ms, plus the work itself. I estimate 1-3 ms.

## 5. The smallest first step

**Count the 15 drawn prompts, without any patch.** E015 is planned anyway. It has to run with the detailed log (`-lv 5`). `python -B results\drafting-ideas\run_ideas.py e015 --work DIR` does that, and then replays the trees.

- **Limit, set before any of these prompts was drafted:** go on only if branches leave at least **10% at the median of the 12 prose prompts**, own and drawn, after taking off 5 ms per round. This is E011's limit, now with the costs included. On our own three prompts it would be 9.2%, so it just fails today.
- **My prediction (24 December, 09:23):** about +9% (5-13%). 35% sure that it passes.
- **Result (E015, 11:41-11:51): +9.9%, so it misses the limit.** The 12 prompts gain between 5.7 and 13.0%. The luck of the rounds alone allows a median from 7.9 to 12.0% (90% range). Code and reasoning stay between -1.6 and +2.6%. All prompts: `results\drafting-ideas.md`, counts for all 20 tuning prompts.

**If it had passed**, these would have been the next steps:

1. Add #35096 and the missing parts for Qwen3.5 with way B, so without new GPU code. Test it on the CPU: every token of a tree must get the same result as in a plain chain. This tests parents, attention and undoing, where mistakes are most likely.
2. Write the GPU part (way A). Compare it only with an unpatched build from the same compiler.

## 6. Why not now

- **The effect is small and hard to prove.** 6-7% at the median does not change the answer on 3x. Timing would need many rounds to show it, although the token counts are exact.
- **The base may still change.** OpenVINO is no longer a reason: it reached 1.25x in round 1 of the official session, our llama.cpp setup 2.39x. But if N9 leads to our own build, the tools and the unpatched comparison build will exist already, and branches become cheaper to add.
- **The pull request may still change,** because nobody has reviewed it.

## 7. Also checked

- **Word statistics on top (free, no training):** DForkTree publishes counts from 95.6 million tokens written by Qwen3.5-4B. Applied to our logged candidates, they change the gains of the tree to +4.7% code, +7.5% factual, +15.0% summary, +18.8% creative and -1.2% reasoning. The median stays the same. With a plain chain they give -5 to +4%. Not worth it now. Our log holds only three candidates per guess, the original uses 16.
- **Side find, for every pass and without changed answers:** the Vulkan version writes the new state to a temporary place and then copies it. An open draft by PrajwalMukatti ([#27973][p73], 73 new lines) writes it directly, as CUDA and SYCL already do. It could save **at most 3.2 ms per pass** (calculated): 2% in plain writing and 1.3% per DFlash round. It is older than the replay change, would have to be adapted, and was not tested on a real GPU.
- **Possible conflict:** [#35618][p18] by jeffbolznv changes the same GPU program.

## Not verified

- No time was measured. The line counts are estimates.
- Whether Intel's compiler really keeps the second set of numbers inside the GPU. If not, each new branch costs about 1.6 ms, and way A about 6-9 ms per round.
- The replay keeps the places where the measured rounds started. With branches they would start elsewhere.
- Only temperature 0 was looked at.
- The papers are preprints. I read them through summaries of their web versions, not line by line.

[draft]: https://github.com/ggml-org/llama.cpp/blob/b13683/common/speculative.cpp#L1335
[gdn]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/vulkan-shaders/gated_delta_net.comp
[seqrm]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-memory-recurrent.cpp#L254
[replay]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/models/delta-net-base.cpp#L127
[maxsrc]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/include/ggml.h#L51
[arsh]: https://github.com/ArshM17-NV
[p95]: https://github.com/ggml-org/llama.cpp/pull/35095
[p96]: https://github.com/ggml-org/llama.cpp/pull/35096
[p97]: https://github.com/ggml-org/llama.cpp/pull/35097
[p98]: https://github.com/ggml-org/llama.cpp/pull/35098
[p31669]: https://github.com/ggml-org/llama.cpp/pull/31669
[p73]: https://github.com/ggml-org/llama.cpp/pull/27973
[p18]: https://github.com/ggml-org/llama.cpp/pull/35618
[ddtree]: https://arxiv.org/abs/2604.12989
[treewy]: https://arxiv.org/abs/2608.20961
[dfork]: https://arxiv.org/abs/2611.12356
[lumo]: https://arxiv.org/abs/2609.23900
