# Third-party parts

What others made and what is part of this repository. Our own texts and code do not have a licence yet.

| Part | Where it is in here | By | Licence |
|---|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp), build b13683 | Lines of its source code in all 14 patches in `engines\patches\`, `engines\patches\llama\` and `engines\patches\branches\`. 0009 holds changed copies of its programs, and 0014 a new one written after them | The ggml authors | MIT: `engines\patches\LICENSE-llama.cpp` |
| Patch 0001 of [yoga-ai](https://github.com/francescobianco/yoga-ai) | Basis of `engines\patches\0002-vulkan-few-token-shape.patch`, which `branches\0013-vulkan-two-shapes.patch` extends | francescobianco | MIT: `engines\patches\LICENSE-yoga-ai` |
| Branch [`vulkan-gdn-cache-store`](https://github.com/ravel7524/llama.cpp/tree/vulkan-gdn-cache-store), which improves llama.cpp's open [pull request 27973](https://github.com/ggml-org/llama.cpp/pull/27973) | Basis of `engines\patches\0003-vulkan-gdn-direct-state.patch` | ravel7524 and PrajwalMukatti | MIT, as part of llama.cpp |
| llama.cpp's open [pull request 27652](https://github.com/ggml-org/llama.cpp/pull/27652) and [vulkancliff](https://github.com/djcdevelopment/vulkancliff) | Only the idea and the name of a variable in `engines\patches\0001-vulkan-mmv-max-cols.patch` | djcdevelopment | MIT |
| [SVD-softmax](https://papers.nips.cc/paper_files/paper/2017/file/4e2a6330465c8ffcaa696a5a16639176-Paper.pdf) (2017) | Only the idea of the two steps in `engines\patches\llama\0004-llama-word-table.patch`. The code is new | Shim and others | A paper, no code used |
| [SpecVocab](https://arxiv.org/abs/2602.13836) | Only ideas in `engines\patches\llama\`: scoring scattered rows without copying them (0005), and sifting a helper's own tokens first (0007). The code is new | The authors of the paper | A paper, no code used |
| llama.cpp's open pull requests [35095](https://github.com/ggml-org/llama.cpp/pull/35095), 35096, 35097 and 35098 | Only the way of checking trees of guesses, in `engines\patches\branches\0009` to `0012`. Their code is not in here | ArshM17-NV | MIT, as part of llama.cpp |
| The replay of open tokens in llama.cpp ([pull request 31669](https://github.com/ggml-org/llama.cpp/pull/31669), merged) | Used by the same patches, as part of llama.cpp b13683 | am17an | MIT, as part of llama.cpp |
| The helper [DFlux](https://arxiv.org/abs/2611.33004) | Only its way of choosing guesses: `engines\patches\llama\0007` and `engines\patches\branches\0011` are written for it. The code is new, and the weights are not in here | SJTU-DAI-Sys | No licence stated for the weights, see below |
| Questions from [MT-bench](https://github.com/lm-sys/FastChat/tree/main/fastchat/llm_judge) | Numbered prompts in `bench\prompts\` and `bench-next\prompts\`. Which one comes from where: `research\prompt-selection.md`, section 6 | The authors of FastChat | Apache-2.0: `research\prompt-sources\mt-bench\LICENSE` |
| Questions from [GSM8K](https://github.com/openai/grade-school-math) | As above | OpenAI | MIT: `research\prompt-sources\gsm8k\LICENSE` |

The numbered prompts were taken from the question file of [Spec-Bench](https://github.com/hemingkx/Spec-Bench) (Apache-2.0: `research\prompt-sources\spec-bench\LICENSE`).

**Used, but not in here**

- **Models and helper models:** `models\MANIFEST.md` names their sources, licences and hashes. DFlux states no licence for its weights, so neither the file nor a converted copy may be passed on.
- **Engines:** `engines\VERSIONS.md`.
- **The question file of Spec-Bench, and three prompts with news articles from CNN/Daily Mail:** the copyright of the articles is unclear. `research\prompt-selection.md` says how to rebuild them, and `results\withheld-sha256.txt` holds the hashes.
