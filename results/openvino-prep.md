# Rows 15 and 27: OpenVINO, prepared and checked

**24 December 2026. There are no speeds in this file.** One short request per setup shows only whether it loads, whether the text is readable, how much RAM it needs and whether guesses are accepted. The checks before 07:35 also ran on a processor that was held at about 0.4 GHz.

## Short answer

- **Row 27 (llama.cpp's OpenVINO build) is ready to be timed on the GPU,** with DFlash and with MTP. It reads our own model file, so it can count toward 3x.
- **Its RAM problem is solved.** With four settings, DFlash peaks at 17,557 MiB and leaves 6,424 MiB free. Before, it passed 22,491 MiB and had to be stopped.
- **Row 27 on the CPU with drafting is not checked yet.** Those two checks are ready to start.
- **Row 15 (OpenVINO's own server) works on the GPU** without drafting and with MTP. DFlash and the CPU are not checked yet.
- **`bench\` needs a change before either row can be timed:** row 27 needs the flag `--no-warmup` allowed, row 15 needs a new engine class.
- **State:** paused again at 09:00 for the official benchmark session. Six checks are open. To continue, see "Run the open checks" below.

## Words

- **OpenVINO:** Intel's software for running models on its chips. Row 27 uses it inside llama.cpp, with our own model file. Row 15 uses Intel's own server, with a converted model.
- **Drafting:** a small helper guesses the next few tokens, and the main model checks them all at once. DFlash and MTP are two such helpers.
- **Compiling:** before its first answer, OpenVINO builds a version of the model for this chip, a bit like the production build of a web app. This is the moment that needs the most RAM.
- **Graph:** the list of calculations that is compiled. A different list means another compile.

## Results

Each check sent the harness's `factual` prompt once and asked for 64 tokens.

| Row | Drafting | Chip | Loads | Text | Accepted guesses | Peak RAM | Lowest free RAM | In use at the end |
|---|---|---|---|---|---|---:|---:|---:|
| 27 | DFlash, 7 guesses | GPU | yes | readable | 34 of 190, 28 rounds | 17,557 MiB | 6,424 MiB | 10,158 MiB |
| 27 | MTP add-on, 2 guesses | GPU | yes | readable, identical to DFlash | 35 of 54, 27 rounds | 16,109 MiB | 6,400 MiB | 9,108 MiB |
| 27 | DFlash, 7 guesses | CPU | *not run yet* | | | | | |
| 27 | MTP add-on, 2 guesses | CPU | *not run yet* | | | | | |
| 15 | None | GPU | yes | readable | n/a | 15,480 MiB | 8,150 MiB | 7,246 MiB |
| 15 | MTP, 2 guesses | GPU | yes | readable, identical to no drafting | 33 of 59, 30 rounds | 16,386 MiB | 7,110 MiB | 9,463 MiB |
| 15 | DFlash, 7 guesses | GPU | *not run yet* | | | | | |
| 15 | None | CPU | *not run yet* | | | | | |
| 15 | MTP, 2 guesses | CPU | *not run yet* | | | | | |
| 15 | DFlash, 7 guesses | CPU | *not run yet* | | | | | |

- **Free RAM before each start:** 23,100 to 24,100 MiB. A check stops the engine if less than 2,048 MiB stay free.
- **DFlash accepted 18% of its guesses here, against 27% with the Vulkan build** on the same question (`results\feasibility.md`). That was over 256 tokens and with another draft file, so 64 tokens cannot show whether this build is worse.
- **Predicted beforehand, row 27:** DFlash on the GPU 13,500 to 18,100 MiB, MTP 14,500 to 17,500 MiB. Both came out inside. Still open, on the CPU: DFlash 16,000 to 20,000 MiB, MTP 14,500 to 18,500 MiB.
- **Predicted beforehand, row 15:** it loads on the GPU (85%) and on the CPU (90%), MTP works on both (75%), DFlash works on the GPU (65%) and on the CPU (60%). Without drafting on the GPU I expected 10,000 to 12,000 MiB, **but it took 15,480 MiB**. Still open: 11,000 to 14,000 MiB with DFlash on the GPU, probably also too low, and 8,000 to 12,000 MiB on the CPU.

## Row 27: llama.cpp's OpenVINO build

### Start it

PowerShell, in the project folder:

```powershell
$env:GGML_OPENVINO_DEVICE = "GPU"                # or "CPU"; the -dev flag does not choose the device here
$env:GGML_OPENVINO_GPU_HOST_GET_ROWS = "1"       # GPU only
$common = "-c 4096 -np 1 --host 127.0.0.1 --port 18095 --seed 42 --no-cache-prompt --cache-ram 0 --no-mmproj --offline --no-ui -lv 4 --no-warmup -b 512 -ub 128" -split " "
$exe = "engines\llama.cpp-b13683-openvino\llama-server.exe"

# DFlash, 7 guesses
& $exe -m models\gguf\Qwen3.5-9B-Q4_K_M.gguf -md models\gguf\qwen3.5-9b-zlab-dflash-Q4_0-full248k-cen-Q4_0.gguf --spec-type draft-dflash --spec-draft-n-max 7 --spec-draft-p-min 0 @common

# MTP, 2 guesses
& $exe -m models\gguf\Qwen3.5-9B-Q4_K_M.gguf -md models\gguf\Qwen3.5-9B-MTP-ONLY-Q4_K_M.gguf --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-p-min 0 @common
```

Use the DFlash file with the **full vocabulary**, as above. The build rejects the `d2t` table in the other one.

### Entries for `bench\config.toml`

Tested on a copy with the harness's own loader. They are accepted as soon as `--no-warmup` is off the `MANAGED` list in `bench.py`. That is safe, because the harness's own warm-up round compiles everything before the first measured answer.

```toml
[models.main-dflash-full]   # row 27: the DFlash draft without the d2t table, which the OpenVINO build rejects
path = "models/gguf/qwen3.5-9b-zlab-dflash-Q4_0-full248k-cen-Q4_0.gguf"
sha256 = "b4381f2af108206a02b846d9154580b4ef515edafc1d2691f39b76e275396c26"
source = "https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash-GGUF"
draft_only = true

server-openvino-gpu-dflash = { row = 27, base = "server-openvino-gpu", draft_model = "main-dflash-full", env = { GGML_OPENVINO_GPU_HOST_GET_ROWS = "1" }, add = ["--no-warmup", "-b", "512", "-ub", "128", "--spec-type", "draft-dflash", "--spec-draft-n-max", "7", "--spec-draft-p-min", "0"] }
server-openvino-gpu-mtp-n2 = { row = 27, base = "server-openvino-gpu", draft_model = "main-mtp", env = { GGML_OPENVINO_GPU_HOST_GET_ROWS = "1" }, add = ["--no-warmup", "-b", "512", "-ub", "128", "--spec-type", "draft-mtp", "--spec-draft-n-max", "2", "--spec-draft-p-min", "0"] }
```

For a fair comparison, the run without drafting should use the same four settings.

### Why it ran out of RAM, and what fixed it

**The cause** (from the source code; it fits the measured curve):

- Every different graph gets its own full copy of the weights on the GPU, and this GPU uses normal RAM.
- llama.cpp's warm-up compiles the main model once. DFlash then needs extra outputs from it, which makes a different graph and a second full copy. The first copy is never used again, but it stays.
- Before each new compile, the weights of both models are written back into RAM.

**The fix:**

| Setting | What it saves |
|---|---|
| `--no-warmup` | The useless copy: 5,857 MiB (measured size of one copy) |
| `GGML_OPENVINO_GPU_HOST_GET_ROWS=1` | A converted copy of the word table in every graph that uses it: about 970 MiB each (calculated) |
| `-b 512 -ub 128` | Smaller working buffers: about 1,660 MiB (from the sizes in the two logs) |

**Without `--no-warmup`, only about 570 MiB would stay free** (calculated), so that flag is essential.

**Where the RAM goes now** (DFlash on the GPU, measured every second in `27-gpu-dflash7-a.memory.csv`):

1. **First low point, 6,863 MiB free:** while the main model compiles, the GPU part of the memory climbs from 1,955 to 7,812 and then 13,651 MiB, and falls back to 8,740 MiB. Apparently OpenVINO holds a second full copy, but only while it compiles.
2. **Second low point, 6,424 MiB free:** 4,861 MB of weights are written back into RAM for the draft's second graph. Seconds later, 7,274 MB are released.
3. **From then on:** about 10,200 MiB in use and 13,800 MiB free.

**If more room is needed, for example for long chats** (not tried):

- **Draft on the CPU** (`-devd none`): I expect 2,000 to 2,500 MiB less.
- **Keep compiled models on disk** (`GGML_OPENVINO_COMPILED_MODEL_CACHE_DIR`, later also `GGML_OPENVINO_COMPILED_MODEL_CACHE_ONLY=1`): later starts would skip compiling. I expect a peak of 8,500 to 11,000 MiB then. The first start still needs the full amount.
- **Not useful:** `GGML_OPENVINO_COMPILE_MEM_SPILL`, because on Windows it does not lower the peak while RAM is free. `-lm none`, because it switches off the release of weights.

## Row 15: OpenVINO's own server

### Start it

```powershell
$ovms = "$PWD\engines\ovms-2026.5.1\ovms"
$env:PYTHONHOME = "$ovms\python"
$env:PATH = "$ovms;$ovms\python;$env:PATH"
$env:OPENVINO_LOG_LEVEL = "2"                    # makes it print the accepted guesses
$main = "$PWD\models\openvino\Qwen3.5-9B-int4-ov"
$common = @("--rest_port","18096","--rest_bind_address","127.0.0.1","--model_path",$main,"--model_name","qwen3.5-9b","--task","text_generation","--target_device","GPU","--enable_prefix_caching","false","--log_level","DEBUG")

& "$ovms\ovms.exe" @common                                                                        # no drafting
& "$ovms\ovms.exe" @common --draft_model_path $main                                               # MTP: its head is in the main folder
& "$ovms\ovms.exe" @common --draft_model_path "$PWD\models\openvino\Qwen3.5-9B-DFlash-int4-ov"    # DFlash
```

For the CPU, replace `GPU` with `CPU`. The server is ready when `http://127.0.0.1:18096/v1/config` contains `"AVAILABLE"`.

### Match our harness

Send `POST /v3/chat/completions`:

```json
{"model": "qwen3.5-9b", "messages": [{"role": "user", "content": "[Request 002001]\n\nQUESTION"}],
 "max_tokens": 256, "temperature": 0, "seed": 42, "repetition_penalty": 1.0,
 "chat_template_kwargs": {"enable_thinking": false}, "num_assistant_tokens": 7,
 "stream": true, "stream_options": {"include_usage": true}}
```

| Our harness | Here |
|---|---|
| Temperature 0, seed 42, no repeat penalty, 256 tokens | In the request, as above |
| Thinking off | `chat_template_kwargs`, as above |
| No prefix caching | `--enable_prefix_caching false` at the start. **It is on by default.** `cached_tokens` in the reply must be 0 |
| 7 guesses | `num_assistant_tokens` in every request; without it the server uses 5. Leave it out for runs without drafting |
| One chat | Send one request at a time |
| Context of 4,096 tokens | No such setting; its memory for the chat grows as needed |

**What cannot be matched:** the model file. This one stores its layers as 4-bit numbers and its two word tables as 8-bit (read from its files), while ours mixes 4, 5 and 6 bits. So row 15 compares engines and cannot count toward 3x.

**What differs by default: the chat memory (KV cache).** On the GPU this server stores it as 4-bit numbers (`KV_CACHE_PRECISION: u4` in its log), while llama.cpp uses 16-bit ones. That saves RAM and may change answers slightly, so mention it with any result.

**What already matches:** both engines count 87 tokens for the same question, so the prompt format is the same length. `cached_tokens` was 0. With and without MTP, the server sent 62 pieces for 64 tokens.

### The DFlash draft

There was no ready-made file for this version, so I exported one: 671 MB, all 43 large weight tables at 4 bits, about 5 minutes. No code from the model's page was needed or run. Command and hashes: `models\MANIFEST.md`, entry m.

### What `bench\` needs to time this server

I read its code and changed nothing.

- **A new engine class** next to `LlamaServer`, registered in `ENGINES`, with `image = "ovms.exe"`. It has to set `PYTHONHOME` and `PATH` itself, because a run may only set variables with certain prefixes.
- **Its own start command, readiness check and version check** (`ovms.exe --version`). `server_args` and `/health` belong to llama.cpp.
- **Chat endpoint only.** There is no `/apply-template`, so send the question as a message and compare `prompt_tokens` with llama.cpp's count.
- **Our own clock.** The server reports token counts but no times. Compare `gen_tps_client` of both engines, never this one's `gen_tps_client` with llama.cpp's own `gen_tps`. For reading, only the first-token wait can be compared.
- **Another end signal.** `read_event` waits for `timings`; here the last event carries `usage`.
- **Accepted guesses** are only in the server's log. Keep `OPENVINO_LOG_LEVEL` the same in all runs that are compared.
- **Model check:** a folder instead of one file.
- **Early and late speed of an answer:** the harness needs about one piece per token and allows a difference of 3%. 62 pieces for 64 tokens is just outside that, so check this with full-length answers.

## What failed

| What | Why | State |
|---|---|---|
| Row 27, DFlash with the shortened draft file (06:02 on the GPU, 06:08 on the CPU, by the feasibility check) | The build rejects the 64-bit `d2t` table, and RAM fell to the 2 GiB limit | Solved with the full-vocabulary file and the four settings |
| Row 27, first try with the full-vocabulary file (06:30) | Free RAM fell to 1,884 MiB before the first token. Another small smoke test ran beside it for ten minutes | Inconclusive then; explained and solved above |
| Installing the export tools (twice) | An old `requests` from a second package index; then "Access is denied" while a folder was renamed | Third try worked, with one index and `torch` below 2.16 |

## Run the open checks

When the engine is free, delete the file `STOP` (it blocks every start), then run this in the project folder:

```powershell
Remove-Item results\openvino-prep\STOP
python -B results\openvino-prep\check.py 15-gpu-dflash7 15-cpu-plain 15-cpu-mtp2 15-cpu-dflash7 27-cpu-dflash7-a 27-cpu-mtp2-a
```

- After 14 minutes it starts no further check, so that others get a turn. Run it again with the names that are left.
- `check.py --list` shows all names.

- It sends one request, stops the engine below 2 GiB of free RAM, and holds `engines\IN-USE.txt` while it runs. A file named `STOP` in its folder stops it at once.
- Per check it saves the result (`.json`), the engine's log (`.engine.log`) and the RAM over time (`.memory.csv`). It never overwrites them.

## Sources

Everything was read at the exact version we use.

- **llama.cpp b13683:** [guide to its OpenVINO build](https://github.com/ggml-org/llama.cpp/blob/d5805a310531ead22814f7be4c148252bb0bcb4b/docs/backend/OPENVINO.md), [its settings](https://github.com/ggml-org/llama.cpp/blob/d5805a310531ead22814f7be4c148252bb0bcb4b/ggml/src/ggml-openvino/dev_doc/OpenVINO-ENV-VARS.md), and the source files `ggml/src/ggml-openvino/utils.cpp`, `ggml/src/ggml-openvino/ggml-openvino.cpp`, `src/llama-context.cpp`, `common/common.cpp`
- **OpenVINO Model Server 2026.5.1:** [start options](https://github.com/openvinotoolkit/model_server/blob/v2026.5.1/docs/parameters.md), [chat requests](https://github.com/openvinotoolkit/model_server/blob/v2026.5.1/docs/model_server_rest_api_chat.md), [drafting example](https://github.com/openvinotoolkit/model_server/blob/v2026.5.1/demos/continuous_batching/speculative_decoding/README.md), [Windows setup](https://github.com/openvinotoolkit/model_server/blob/v2026.5.1/docs/deploying_server_baremetal.md)
- **Earlier checks of the same build without drafting:** `results\feasibility.md`
