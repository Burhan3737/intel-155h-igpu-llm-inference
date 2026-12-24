# How the extra benchmark prompts were chosen

**Prompt set final:** 2026-12-24, 07:38. All 30 files are in `bench-next\prompts\`, and every answer reaches at least 100 tokens.

**Status:** rule fixed on 2026-12-24 at 07:01, before anything was drawn. Drawn once, at 07:02 on the same day. No filter was changed afterwards, and no prompt was swapped. Later edits to this file only added results and warnings and made the wording clearer.

**Why a rule:** drafting (letting a small helper model guess the next words) is faster on predictable answers. Whoever picks the prompts could therefore pick the result. So a fixed rule and a random draw decide here, and no single prompt was judged.

**The rule in one sentence:** take every fitting category of Spec-Bench, a public benchmark made for testing this technique, remove what cannot be tested here, put the rest into a random order with seed 42, and use the first ten of each type.

**Do not look up held-out prompts while tuning.** This file names them only by ID and hash.

## 1. Source

[Spec-Bench](https://github.com/hemingkx/Spec-Bench) (Xia et al., [ACL Findings 2024](https://arxiv.org/abs/2401.07851)), one file with 480 prompts.

| | |
|---|---|
| File | `data/spec_bench/question.jsonl`, 698,768 bytes, saved as `research\prompt-sources\spec-bench\question.jsonl` |
| Revision | commit `fd2c1cd7d2201ef71db4c5f4e455008f017967bf` (2025-04-22). The file itself has not changed since 2024-02-21, long before the tested model and its drafts existed. |
| SHA-256 | `4b6d33e79484f9841c487ee87d1cf6aa8c6066f61d5d482ff09e5a007fafdf04` |
| Licence | Apache-2.0 for the repository. It says nothing separate about the data. |

It has six tasks with 80 prompts each, which its authors drew at random from public test sets. The prompts used here come from three of these sets:

| Part | Original | Licence on the original page | Checked |
|---|---|---|---|
| `writing` to `humanities`, 10 each | [MT-bench](https://github.com/lm-sys/FastChat/tree/main/fastchat/llm_judge), all of its 80 questions, commit `b494d0c6b4e7935f1764f8439e75da3e66beccc7` | Apache-2.0 | All 80 first turns are identical |
| `math_reasoning`, 80 | [GSM8K](https://github.com/openai/grade-school-math) test set, 1,319 problems, commit `b0bb162abedc65e1fdd8e93ed090fd7598ee68bc` | MIT | All 80 are in it |
| `summarization`, 80 | [CNN/Daily Mail](https://huggingface.co/datasets/abisee/cnn_dailymail), news articles from 2007 to 2015 | Apache-2.0, stated for version 1.0.0. The page does not mention the publishers' copyright in the articles. | Not compared, because the original is large |

The first two originals are in `research\prompt-sources\` too, only for this check:

- `mt-bench\question.jsonl`, SHA-256 `119565adbab82227089cefdb44c8d7e2cf04dc0a0ec233634c82e7d4e2a944f7`
- `gsm8k\test.jsonl`, SHA-256 `3730d312f6e3440559ace48831e51066acaca737f6eabec99bccb9e4b3c39d14`

**Considered and not used:** [SPEED-Bench](https://huggingface.co/datasets/nvidia/SPEED-Bench) (NVIDIA, 2026) has 80 prompts in each of 11 categories. Its [licence](https://www.nvidia.com/en-us/agreements/enterprise-services/nvidia-evaluation-dataset-license-agreement/) allows only internal evaluation and forbids passing the prompts on, and part of the file holds placeholders instead of prompts.

## 2. Which category feeds which type

This is the step that needed the most judgement. Every category is listed, and a category is used completely or not at all.

| Our type | Spec-Bench categories | Prompts | Reason |
|---|---|---|---|
| code | `coding` | 10 | Same task |
| factual | `stem`, `humanities` | 20 | MT-bench calls these two "knowledge" |
| summary | `summarization` | 80 | Same task |
| creative | `writing`, `roleplay` | 20 | Both ask for text to be made up |
| reasoning | `reasoning`, `math`, `math_reasoning` | 100 | All ask for a problem to be worked out, as our existing prompt does |
| not used | `qa`, `rag` | 160 | Made from Natural Questions, which expects answers of a few words (median 3.5 in `rag`). Too short to time. |
| not used | `translation`, `extraction` | 90 | No matching type; `translation` starts from German |

## 3. Filters

Only the first turn of a conversation is used. The script applies the same filters to every type, and a prompt is removed if any line applies.

| Filter | Removed if |
|---|---|
| Needs missing material | The request contains a web link; or `attached`, `attachment(s)`, `uploaded`, `screenshot(s)`; or `this`, `these`, `following`, `above`, `below`, `given` or `provided`, then at most one word, then an image, picture, photo, photograph, screenshot, diagram, figure, chart, graph, map, video, recording, file, document, spreadsheet, PDF, website, webpage, page or link |
| Needs current events | The request contains `latest`, `newest`, `most recent`, `news`, `nowadays`, `current events`, `current affairs` or `up to date` |
| Not English | It contains a letter outside the Latin alphabet |
| Does not fit | It has more than 6,000 characters. Even at only 2 characters per token (English usually has over 4), that is 3,000 tokens. With a 1,024-token answer, 72 of the 4,096 tokens remain for the chat format and the request number. |
| Summary length (type `summary` only) | It does not have 554 to 922 words, which is within 25% of the 738 words of our `summary.txt` |

- The two word lists look only at the request, not at an article that comes with it. For summaries the request is always the word "Summarize".
- A coding task about files stays in, because its answer needs no file.
- **Duplicates:** two prompts count as the same if they share at least half of their three-word sequences (shared / all, ignoring case and punctuation). A prompt is skipped if it matches one drawn before it, or any prompt that was already in `bench-next\prompts\`.

## 4. The draw

1. `random.Random(42)` gives **each of the 480 prompts one number, in file order, before any filter is applied.** So a changed filter could remove a prompt or bring one back, but never reshuffle the others. Python's documentation [guarantees](https://docs.python.org/3/library/random.html#notes-on-reproducibility) the same sequence in later versions.
2. Per type, the prompts that pass the filters are sorted by their number, lowest first.
3. Places 1 to 3 are for tuning (`<type>-2.txt` to `<type>-4.txt`), 4 to 6 are held out (`held-out\<type>-2.txt` to `<type>-4.txt`), and 7 to 10 are reserves.
4. The text stays as published. Files are UTF-8 with one line break at the end, like the existing ones.

**When a reserve is used:** only if an answer has fewer than 100 tokens.

- All 30 prompts are checked once, with `server-default` (no drafting), before any of them is used for tuning. Only the token count is looked at. The result files of the harness hold every answer, and possibly the prompt, so nobody who tunes should open those of held-out prompts.
- The place goes to the next unused reserve of that type. If its answer is too short as well, the one after it follows.
- After the first run with drafting on these prompts, nothing is replaced any more.
- The check is done; section 7 has the result.

**Nothing else is ever swapped.** If a filter has to change after the draw, the reason is recorded here, and everything is drawn again with the same seed.

## 5. What was known before the draw

- No prompt was read, but some facts were looked at: prompts per category, lengths, similarity, and the words each filter caught. The filters leave 10 prompts for code, 20 for factual, 22 for summary, 18 for creative and 100 for reasoning.
- The author of this rule had seen project notes on how well drafting worked for the five existing prompts, and MT-bench is so well known that its questions were not new to the author. The seed, the number of prompts and the order of use were given from outside.

## 6. Result of the draw

Each hash covers the whole file, so `sha256sum` on a file must give the same value. For reserves it is the hash the file would have. A second script, written separately, rebuilt the same table and files.

| Length of the ten drawn prompts | Words | Characters |
|---|---|---|
| code | 12 to 92 | 69 to 541 |
| factual | 11 to 49 | 68 to 319 |
| summary | 573 to 901 | 3,425 to 5,261 |
| creative | 27 to 80 | 140 to 511 |
| reasoning | 13 to 98 | 77 to 525 |

| Type | No. | Use | Source ID | SHA-256 of the file |
|---|---|---|---|---|
| code | 1 | code-2.txt | 122 | `0adf5e4326818e452102952a3cc9bf795bdcdc1ebec27a47235a2738ce4b2fa0` |
| code | 2 | code-3.txt | 125 | `eefb3ea8644b5dbb07424be3c02b0a28f10d8ae64f270d05631fc5d540834428` |
| code | 3 | code-4.txt | 127 | `b54c24aaefd5233069be7e13f25dccd3f4a41b9d35a41af0951fa23b75233a5d` |
| code | 4 | held-out\code-2.txt | 123 | `2b6a2c5b695458dc308f6ee0abc26d28d7b130ae73a0825bc8ce94202d584c83` |
| code | 5 | held-out\code-3.txt | 126 | `8b647fba8339e283482e2a640d319c916c9daf47b5c1fe7e3a675bda50f3995d` |
| code | 6 | held-out\code-4.txt | 128 | `c91f547077ec0c7ca8b4ff7481e87ea41d6afaadc0e9dd071912cf8a5f12b200` |
| code | 7 | reserve | 124 | `bac1a4969c0866a89cceebe1746ae654bcad7e13e2e1bd182a85d90540897120` |
| code | 8 | reserve | 130 | `2e1a930eb124ff2dc155e4e6acdf075cd2c12e782dc173e249734b5aaa9813af` |
| code | 9 | reserve | 129 | `7fceced6841ad784f9df1f3eb01ed87797812f727e054c81759e9bafa10a248d` |
| code | 10 | reserve | 121 | `d9e275c61c8ffe1bc9d460bd7d0a1ffe94acb4b334f3f5b42653c71a72e5a2aa` |
| factual | 1 | factual-2.txt | 148 | `33af926f19f306c91e34612b2df4678560703cfb820ad2721560e660d69c5158` |
| factual | 2 | factual-3.txt | 151 | `ea4ae68f1dc07535af34d73d29fa1b5a985f1236fa1c1378cd7e5ea69ea0bb72` |
| factual | 3 | factual-4.txt | 147 | `fa0b977981ef4c2d32f1259711fe659af2c1cb646f8d77a5edc7e7cc83095c30` |
| factual | 4 | held-out\factual-2.txt | 160 | `ad42d37de8b4667cb5cc17cb5e88be6c7e0de6e127905d38db33406f09427c49` |
| factual | 5 | held-out\factual-3.txt | 159 | `d8b297b18c432ac849cedb6339ed94bd22139ac9f1b60859770970ea6c311386` |
| factual | 6 | held-out\factual-4.txt | 150 | `d1ce6b5bf3069e95434185eb3d76c27f8783df70bc43514a8ad1ce9a4cd6891d` |
| factual | 7 | reserve | 154 | `1acd207172b045e60739e26b54af098aa06639954e20a630dfbcf65cbeeef77c` |
| factual | 8 | reserve | 149 | `eb39bfc7be4a7d877a2c352903418b55aee35f9533f68f2f9a1b91ef9bf218c5` |
| factual | 9 | reserve | 156 | `9139a8bdcce55bfcd98b700a964bee6ae2a70928cad82eee025b42eb47a48e07` |
| factual | 10 | reserve | 158 | `be78684bcbf3213f7e1f43475094c61c4b8d7600729b2c0e1e075871b0b93845` |
| summary | 1 | summary-2.txt | 278 | `8cad7a80cce3d1f4d3d4339800826f1a3329f65ea73a7cee10c3555703942b31` |
| summary | 2 | summary-3.txt | 246 | `ed348cad87bf33af62aa1a14bae5bf9942d77810a29f56ecc88bccb574aa7fcf` |
| summary | 3 | summary-4.txt | 311 | `2b9c925dd52d3356f8c54626507217219b2523d551bd376023603708ff72a52a` |
| summary | 4 | held-out\summary-2.txt | 257 | `1aed9e02bb480e235bc12bbab5a6d328597a2d9c65c728a918d33db0f346faf9` |
| summary | 5 | held-out\summary-3.txt | 264 | `9bb2fa01b540eef1352ed1e879bde9d1edc5c2f77121046d9895fa7de32f6350` |
| summary | 6 | held-out\summary-4.txt | 269 | `715066d6cac44bc536cb8f757b77142b80a0e2cbf9f3e8e78d23249525b4e4c3` |
| summary | 7 | reserve | 256 | `a9b72181a7c81c69cf34ae1ff08c130443401e65062bda90773cec4acb2b1923` |
| summary | 8 | reserve | 266 | `24256927e39313d17ba1e277be92996fb1f5a31acabd0e07656984b558eeb11a` |
| summary | 9 | reserve | 258 | `400877754f8950b7ff0ea86d67ec7cd0467eedc571ec3fde2952a1ca1b7fdfc2` |
| summary | 10 | reserve | 270 | `eb93ae4e3ba7b918f8131d7176c24af6b8a1f06df2965abeb4a387d77abb2752` |
| creative | 1 | creative-2.txt | 100 | `d39c8d67007a1e7b67b872fe7bd15c620ced3d65f3a71b42a96fdd8bb5ef70b6` |
| creative | 2 | creative-3.txt | 82 | `8837eab152daee0153137f4d23000a8d5f0ac52553d7a562c468661d5a2cdd85` |
| creative | 3 | creative-4.txt | 93 | `28d397d990ced3c37a0dfc33986cea67f35499f3f9f7aea0d5f14a5b1d87960f` |
| creative | 4 | held-out\creative-2.txt | 90 | `4406768c7aa8decb0ffc35e75d5cd66a7e9ce189b6abec7b5040304fc8cf2667` |
| creative | 5 | held-out\creative-3.txt | 88 | `4e18d4b323f5bd64667c7048b2ec22931deb857ac4d631cdc1f4220f50b81029` |
| creative | 6 | held-out\creative-4.txt | 94 | `05e7b938749d52cece466564d9711ea3ee60f1c0b5c7ace26f165c1986a3d8af` |
| creative | 7 | reserve | 91 | `c66b87f5ded4e5027b37be50d10a907e1b6010d6cb91af401cd047ed0f37bd3a` |
| creative | 8 | reserve | 97 | `f41208b96e1d6d105d39146738ccda546dde15a184f17185dbc7bb292cfe09b3` |
| creative | 9 | reserve | 84 | `1bf5e5354ff6ff5ac0111066115ff51e7364d7f258c56f7f6ec74c842e14c4fb` |
| creative | 10 | reserve | 83 | `f895fbbe89c6ce020ce1043614ea079aa663ebfe5c3dc7918a96b38c67017b8f` |
| reasoning | 1 | reasoning-2.txt | 475 | `5c8f8656174cec365730297823acdc65407e0ad2c418413e0ca86eace909c280` |
| reasoning | 2 | reasoning-3.txt | 449 | `f10bb8aa9226124293cfb0785a12d8bd37e67c38f0d0a2f089fdf1d37dd79a48` |
| reasoning | 3 | reasoning-4.txt | 423 | `716206bf62312e734ec869a8d859e9abbec419055830e3713a3a947fcbd574cf` |
| reasoning | 4 | held-out\reasoning-2.txt | 405 | `ef335ad235cc7e496294071c02de68bea5d9f444bc564adc641e10f4417da1bf` |
| reasoning | 5 | held-out\reasoning-3.txt | 456 | `fe69b592e7bb5601947b6f851f385933c2e90ca1928c3c562fe2c618f0d67276` |
| reasoning | 6 | held-out\reasoning-4.txt | 107 | `eace022cd251f97c10a373b37ae595c6ff8c7d1b5ae788d4df872d4b8ef475ef` |
| reasoning | 7 | reserve | 108 | `80b046c84757cf41999f912cc55b5d04063e055ce823f9146958dd76e3a52d41` |
| reasoning | 8 | reserve | 414 | `b8eb18cb5744c69f9e2a4ab57fa26cf1686a4c1356e87f498b4b887287607822` |
| reasoning | 9 | reserve | 439 | `99719b2d3925897a3879481c38f3260a211cc75487cad056db32c83a803139f3` |
| reasoning | 10 | reserve | 434 | `dfd6ec073613b074c0e7913ef26da19fe481005c410f78490e9afc607d5519b4` |

## 7. Length check

Done on 2026-12-24 from 07:18 to 07:38, with plain llama.cpp and the flags of `server-default`: Vulkan build b13683, no drafting, context 4,096, temperature 0, seed 42, thinking off, no prompt cache. Each prompt was asked once, with request number 001001, and every answer was stopped at 100 tokens. No answer was read or saved.

| Type | Reached 100 tokens (source IDs) | Too short (source ID: tokens) | Replaced | Reserves left |
|---|---|---|---|---|
| code | 122, 125, 127, 123, 126, 128 | none | 0 | 4 (124, 130, 129, 121) |
| factual | 148, 151, 147, 160, 159, 150 | none | 0 | 4 (154, 149, 156, 158) |
| summary | 278, 246, 311, 257, 264, 269 | none | 0 | 4 (256, 266, 258, 270) |
| creative | 100, 82, 93, 90, 88, 94 | none | 0 | 4 (91, 97, 84, 83) |
| reasoning | 475, 449, 423, 405, 456, 107 | none | 0 | 4 (108, 414, 439, 434) |

The longest prompt has 1,202 tokens, chat format and request number included. With an answer of 1,024 tokens that makes 2,226 of 4,096.

## 8. How to repeat it

```powershell
python -I research\select_prompts.py                              # shows the table above and compares the files with it
python -I research\select_prompts.py --pool                       # counts what each filter removes
python -I research\select_prompts.py --write --too-short ID ID    # would replace too short prompts; not needed, see section 7
```

- If the source file is missing, the script prints the address to download it from. It accepts only the pinned version.
- It writes to `bench-next\prompts\`. Add `--prompts bench\prompts` for the other folder.
- SHA-256 of the script, unchanged since before the draw: `ceee8658e2696c3546514591c1151338c8edca195f87daecb8a8c7686c905937`

## 9. Known limitations of the prompt set

1. **The prompts are public and well known.** The model and its drafts may have seen them in training. The [page of the DFlash draft](https://huggingface.co/z-lab/Qwen3.5-9B-DFlash) names GSM8K and MT-Bench as its own test sets, and 24 of the 30 prompts come from those two. The [DFlash paper](https://arxiv.org/abs/2602.06036) names other data for training, but we found no check for overlap in it. Holding prompts back does not solve this, because both halves come from the same sets. **Counter-check:** our ten self-written prompts are unpublished, so report them separately. If they gain clearly less, the public prompts flatter drafting.
2. **There are few of them.** With three per type and set, one unusual prompt can move the result of its type. Spec-Bench has only ten coding prompts, so all ten are used, and the draw only decided their order.
3. **The categories are broad.** `writing` and `roleplay` also hold business texts and advice, so a prompt may fit "creative" only loosely. By this rule it stays.
4. **Reasoning is mostly school maths:** 8 of the 10 drawn prompts are GSM8K word problems.
5. **The table in section 2 is a judgement,** made with knowledge of earlier results (section 5).
6. **Not covered:** follow-up questions, long chats, other languages and topics after 2023.

## 10. Before publishing the project

Leave out `summary-2.txt` to `summary-4.txt` in both folders, and `research\prompt-sources\spec-bench\`. The dataset page does not say whether the news publishers agreed to the licence. Readers can recreate the files with the script. Check the result files of these prompts too, because they may repeat the article.
