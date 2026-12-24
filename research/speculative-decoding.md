# Speculative decoding for the fixed test model: DFlash or MTP?

Checked 2026-12-24 against llama.cpp tag `b13683` (commit `d5805a31`), the Hugging Face model cards, and the downloaded GGUF's own metadata. **No model was loaded or run**, so this says what should work according to the source code, not how fast it is on this laptop.

## Answer

**Use DFlash with `Qwen3.5-9B-Q4_K_M.gguf`. MTP does not work with that file on its own**, because the file has no MTP tensors.

```powershell
# CPU only. "before" run: the same command without the last four flags.
.\llama-server.exe -m models\gguf\Qwen3.5-9B-Q4_K_M.gguf --no-mmproj -dev none -c 4096 -np 1 --port 8080 `
  -md models\gguf\qwen3.5-9b-zlab-dflash-Q4_0-raw-d2t98k-Q4_0.gguf `
  --spec-type draft-dflash --spec-draft-n-max 7 --spec-draft-p-min 0
```

- For the integrated GPU, replace `-dev none` with `-dev Vulkan0 -ngl all -ngld all`. The draft follows `-dev` unless `-devd` is set [L1].
- The main model file is identical before and after, so this is a clean "same model, faster" comparison.
- `--spec-type`, `-md` and `--spec-draft-*` are not `llama-bench` options, so measure this with `llama-server`.

| Option | Works with our Q4_K_M in b13683? | Extra file | Main model unchanged? |
|---|---|---|---|
| **DFlash draft** | **Yes, by source and draft author's test** | 965,124,512 bytes (downloaded) | Yes |
| MTP, our file alone | **No** | none | n/a |
| MTP, Unsloth's MTP file | Yes, but it replaces our file | 5,868,826,976 bytes | **No** |
| MTP, separate MTP-only head | Yes by source; not tested by anyone I found on this exact pair | 1,576,551,712 bytes (downloaded) | Yes |

## Evidence: our file has no MTP tensors

Read from the downloaded, hash-verified file with a small metadata parser:

| | `unsloth/Qwen3.5-9B-GGUF` (ours) | `unsloth/Qwen3.5-9B-MTP-GGUF`, same filename |
|---|---|---|
| Tensors | 427 | 442 |
| `qwen35.block_count` | 32 | 33 |
| `qwen35.nextn_predict_layers` | absent | 1 |
| MTP tensors (`blk.32.nextn.*`) | **none** | 4, including `blk.32.nextn.eh_proj.weight` |

The base Qwen model was trained with MTP, but this GGUF conversion left the head out.

**What b13683 does with `--spec-type draft-mtp` and our file alone:**

1. The missing metadata key leaves the MTP layer count at 0 [L2].
2. Creating the MTP context then fails with "context type MTP requested but model doesn't contain MTP layers" [L3].
3. The server logs "failed to create MTP context" and model loading fails [L4]. It should stop, not quietly run without speculation.

## Evidence: DFlash works with our file

- `draft-dflash` is a documented type in b13683 [L5].
- The draft's metadata matches our model on every point the code checks [L6]:
  - it reads layers 2, 6, 10, 14, 18, 22, 26 and 30, all within our 32 layers;
  - its encoder input is 32,768 wide, which is 8 layers x our 4,096;
  - it has the same 248,320-token vocabulary.
- It has no input embedding table and borrows the main model's, which the code supports [L6].
- Its trained block size is 16, so `--spec-draft-n-max` can go up to 15. The author chose 7 on a separate tuning set [M1].
- The author tested it with `unsloth/Qwen3.5-9B-GGUF`, file `Qwen3.5-9B-Q4_K_M.gguf` [M1]. The card does not say which llama.cpp build was used.

## If you want MTP as well

**Option 1: Unsloth's MTP file** (not downloaded)

- Repo `unsloth/Qwen3.5-9B-MTP-GGUF`, revision `9716a636ee4b`
- File `Qwen3.5-9B-Q4_K_M.gguf`, 5,868,826,976 bytes, SHA-256 starts `e8dd94817e95d6c0`
- Flags: `--spec-type draft-mtp --spec-draft-n-max 2`, with no `-md`. Unsloth's card uses 6 [M2]; try 1, 2 and 3 first on this laptop.
- **It is not our file plus a head.** 75 of the 427 shared tensors are quantized differently, for example `blk.0.attn_qkv` is Q6_K instead of Q5_K. It needs its own "before" run.
- It has the **same filename** as our baseline. Keep it in a separate folder.

**Option 2: MTP-only head** (downloaded; the cleaner comparison)

- Repo `a4lg/Qwen3.5-9B-MTP-ONLY-GGUF`, revision `b609b41c4092`
- File `Qwen3.5-9B-MTP-ONLY-Q4_K_M.gguf`, 1,576,551,712 bytes, SHA-256 starts `82f356f754e70172`, Apache 2.0
- Flags: `-m models\gguf\Qwen3.5-9B-Q4_K_M.gguf -md models\gguf\Qwen3.5-9B-MTP-ONLY-Q4_K_M.gguf --spec-type draft-mtp --spec-draft-n-max 2`
- b13683 explicitly handles files holding only the MTP layer [L7], and the card documents this use [M3].
- It is a third-party repo. The card calls this method "memory-inefficient", because the head carries its own copies of two large tables.

## What to expect here (derived, not measured)

This laptop is limited by memory bandwidth, so the bytes each draft reads matter:

- **DFlash:** about 0.95 GB per round, for up to 7 guesses in one pass.
- **MTP:** about 1.0 GB per guess (0.16 to 0.17 GB for the layer plus 0.83 GB for the output table), one guess at a time. Two guesses cost about 2 GB.
- One pass of the main model reads about 5.1 GB.

That favours DFlash on paper. Whether either beats plain decoding on this CPU is unknown until it is measured. The author's 2.46x was on an RTX 4090 and must not be quoted as a result for this laptop.

**Output can differ.** The author saw different wording on 63 of 80 prompts even with greedy decoding [M1], so run the quality check in [models.md](models.md).

## Corrections to the other two documents

- `engines-and-optimizations.md` recommends `draft-mtp` with `unsloth/Qwen3.5-9B-MTP-GGUF`. That works with that file, but not with the fixed test model chosen in `models.md`.
- Its "one file serves every step" plan is also valid, but only if every run, including the baseline, uses the MTP file.
- `docs/speculative.md` at b13683 lists `draft-mtp` as an option but has no section describing it. The behaviour above comes from the source code.

## Sources

llama.cpp at tag b13683:

- [L1] `common/arg.cpp`, lines 4473-4479: https://github.com/ggml-org/llama.cpp/blob/b13683/common/arg.cpp#L4473
- [L2] `src/llama-model.cpp`, line 1657: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-model.cpp#L1657
- [L3] `src/llama-context.cpp`, lines 5086-5091: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-context.cpp#L5086
- [L4] `tools/server/server-context.cpp`, lines 1485-1488: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/server/server-context.cpp#L1485
- [L5] DFlash section: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/speculative.md
- [L6] `src/llama-context.cpp`, lines 268-296: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-context.cpp#L268
- [L7] `src/llama-model.cpp`, lines 3903-3922: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-model.cpp#L3903, and `src/models/qwen35.cpp`: https://github.com/ggml-org/llama.cpp/blob/b13683/src/models/qwen35.cpp

Model cards and files:

- [M1] https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash-GGUF
- [M2] https://huggingface.co/unsloth/Qwen3.5-9B-MTP-GGUF
- [M3] https://huggingface.co/a4lg/Qwen3.5-9B-MTP-ONLY-GGUF

Unsloth's MTP file was not downloaded: only its first 32 MB (the metadata header) was read, and its hash is the one Hugging Face lists.
