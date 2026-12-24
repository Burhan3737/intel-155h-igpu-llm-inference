r"""Makes DFlux loadable in llama.cpp b13683. DFlux is a helper for Qwen3.5-9B from Shanghai Jiao Tong University.

    python -I research\dflux_to_dflash2.py names FILE.safetensors
    python -I research\dflux_to_dflash2.py rename --dflux DIR --spaceb DIR --out NEW_DIR
    engines\ov-export\venv\Scripts\python.exe -I research\dflux_to_dflash2.py convert DIR OUT.gguf

According to its source code, DFlux is built like a DFlash2 helper, which llama.cpp can run. Only the names of its tables and
some settings differ. The pattern to follow is SpaceB-Lab's DFlash2 helper for the same 9B.

- "names" prints the name, type and shape of every table in a file.
- "rename" copies DFlux with SpaceB's table names and writes a config.json: SpaceB's, with the values that differ. No weight
  changes. If a table is unknown, missing or has another shape than the settings demand, it says which and writes nothing.
- "convert" makes a GGUF file with llama.cpp's own converter, offline, and checks that the result has the settings of
  config.json. SpaceB's helper goes through it as downloaded.

Run it from the project folder, never from inside a downloaded one. Both downloads are checked against their published hashes,
and no code from the model pages is used. The tests are E042 and E043 in experiments\LEDGER.md.
"""
import argparse
import collections
import hashlib
import importlib.util
import itertools
import json
import os
import re
import runpy
import shutil
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # the llama.cpp source has to stay unchanged
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
spec = importlib.util.spec_from_file_location("trim_mtp", HERE / "trim_mtp.py")
trim_mtp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trim_mtp)

SOURCE = ROOT / "engines/src/llama.cpp-b13683/src"
TARGET = ROOT / "models/openvino/Qwen3.5-9B-int4-ov"  # only Qwen's own small files are read: config.json and the tokenizer
OUR_DFLASH = ROOT / "models/gguf/qwen3.5-9b-zlab-dflash-Q4_0-raw-d2t98k-Q4_0.gguf"
WEIGHTS = "model.safetensors"
DFLUX_SHA256 = "f5631cfa31a3501d1e33fe79e53245d3a9cc8ef4ecbc91adc2fcf1492f8eda6d"
SPACEB_SHA256 = "a331c7764328e2c08dc89f4daf7197b1b0e2cdb186afce67128ff30777e6f81f"
SPACEB_CONFIG_BLOB = "de341f360337305e853ef695a7e8832379fd620f"  # for small files, Hugging Face publishes only git's hash

# Left: the names in the DFlux file, which are those of its source code. Right: SpaceB's.
RENAMES = [
    (r"context\.projection\.", "fc."),
    (r"context\.norm\.", "hidden_norm."),
    (r"backbone\.norm\.", "norm."),
    (r"backbone\.layers\.(\d+)\.input_norm\.", r"layers.\1.input_layernorm."),
    (r"backbone\.layers\.(\d+)\.post_attention_norm\.", r"layers.\1.post_attention_layernorm."),
    (r"backbone\.layers\.(\d+)\.attention\.", r"layers.\1.self_attn."),
    (r"backbone\.layers\.(\d+)\.(mlp|attention_conv|mlp_conv)\.", r"layers.\1.\2."),
    (r"proposal\.residual_corrector\.(predecessor|successor)_codebook(\.weight)?$", r"candidate_selector.\1_codebook"),
    (r"proposal\.residual_corrector\.hidden_projection\.", "candidate_selector.hidden_projection."),
]
# Where DFlux's settings differ from SpaceB's config.json
SETTINGS = {"num_hidden_layers": 5, "num_attention_heads": 16, "num_key_value_heads": 4, "head_dim": 256,
            "sliding_window": 512, "layer_types": ["sliding_attention"] * 4 + ["full_attention"]}
TARGET_LAYERS = [1, 8, 15, 22, 29]


def header(path):
    """The index at the start of a safetensors file, and the position at which the weights begin."""
    with open(path, "rb") as f:
        size = struct.unpack("<Q", f.read(8))[0]
        index = json.loads(f.read(size))
    index.pop("__metadata__", None)
    return index, 8 + size


def names(path):
    index, _ = header(path)
    for name, table in index.items():
        print(f"  {name}  {table['dtype']}  {table['shape']}")
    print(f"{path}: {len(index)} tables")


def new_name(name):
    for pattern, start in RENAMES:
        if m := re.match(pattern, name):
            return m.expand(start) + name[m.end():]
    return name


def needed(tables, config):
    """The tables, with their shapes, that a DFlash2 helper with these settings has. tables: those of SpaceB's helper."""
    hidden, size = config["hidden_size"], config["head_dim"]
    heads, shared = config["num_attention_heads"] * size, config["num_key_value_heads"] * size
    shapes = {"fc": [hidden, hidden * len(config["dflash_config"]["target_layer_ids"])], "q_proj": [heads, hidden],
              "o_proj": [hidden, heads], "k_proj": [shared, hidden], "v_proj": [shared, hidden], "q_norm": [size], "k_norm": [size]}
    out = {}
    for name, shape in tables.items():
        parts = name.split(".")
        if parts[0] != "layers" or int(parts[1]) < config["num_hidden_layers"]:
            out[name] = next((shapes[p] for p in parts if p in shapes), shape)
    return out


def rename(dflux, spaceb, out):
    for path, published in ((dflux / WEIGHTS, DFLUX_SHA256), (spaceb / WEIGHTS, SPACEB_SHA256)):
        with open(path, "rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != published:
                raise SystemExit(f"{path} differs from the published file")
    raw = (spaceb / "config.json").read_bytes()
    if hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() != SPACEB_CONFIG_BLOB:
        raise SystemExit(f"{spaceb / 'config.json'} differs from the published file")
    config = json.loads(raw)

    pattern = {name.removeprefix("model."): table["shape"] for name, table in header(spaceb / WEIGHTS)[0].items()}
    if needed(pattern, config) != pattern:
        raise SystemExit("SpaceB's own tables do not have the shapes that needed() works out, so it cannot judge DFlux's")
    config |= SETTINGS
    config["dflash_config"]["target_layer_ids"] = TARGET_LAYERS

    index, start = header(dflux / WEIGHTS)
    shared = os.path.commonprefix(list(index))  # such as "model.", if every name begins with it
    old = {new_name(name.removeprefix(shared)): name for name in index}
    have, want = {new: index[name]["shape"] for new, name in old.items()}, needed(pattern, config)
    if have != want or len(old) != len(index):
        for name in sorted(have.keys() | want.keys()):
            if have.get(name) != want.get(name):
                print(f"  {name}, in DFlux {old.get(name)}: {have.get(name, 'missing')}, needed {want.get(name, 'no such table')}")
        raise SystemExit(f"DFlux has {len(index)} tables, {len(want)} are needed, and they do not fit. Nothing was written")

    out.mkdir()  # stops here if the folder exists
    head = json.dumps({new: index[name] for new, name in old.items()}).encode()
    head += b" " * (-len(head) % 8)
    with open(dflux / WEIGHTS, "rb") as source, open(out / WEIGHTS, "xb") as copy:
        source.seek(start)
        copy.write(struct.pack("<Q", len(head)) + head)
        shutil.copyfileobj(source, copy, 1 << 24)
    (out / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8", newline="\n")
    print(f"{out}: {len(old)} tables renamed, all shapes fit the settings")


def expected(config):
    """The settings of config.json as they have to appear in the GGUF file. llama.cpp counts the 9B's layers from 1."""
    extra, size = config["dflash_config"], config["head_dim"]
    return {"tokenizer.ggml.mask_token_id": extra["mask_token_id"], **{f"dflash.{key}": value for key, value in {
        "block_count": config["num_hidden_layers"], "embedding_length": config["hidden_size"],
        "feed_forward_length": config["intermediate_size"], "attention.head_count": config["num_attention_heads"],
        "attention.head_count_kv": config["num_key_value_heads"], "attention.key_length": size, "attention.value_length": size,
        "attention.causal": config["is_causal"], "attention.sliding_window": config["sliding_window"],
        "attention.sliding_window_pattern": [kind == "sliding_attention" for kind in config["layer_types"]],
        "rope.freq_base": config["rope_parameters"]["rope_theta"], "rope.dimension_sections": [size // 2, 0, 0, 0],
        "target_layers": [i + 1 for i in extra["target_layer_ids"]],
        **{key: extra[key] for key in ("block_size", "conv_kernel_size", "conv_group_size", "selector_rank", "selector_top_k")},
    }.items()}}


def convert(folder, out):
    if out.exists():
        raise SystemExit(f"{out} exists already; nothing was changed")
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    part = out.with_suffix(".part.gguf")

    # The converter's libraries may neither go online nor write outside the project.
    for key in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"):
        os.environ.pop(key, None)
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1",
                      HF_HOME=str(ROOT / "engines/ov-export/hf-home"))
    # With -I, Python does not look for modules beside a script, so the converter's folder is added here, after all others.
    sys.path.append(str(SOURCE))
    sys.argv = [str(SOURCE / "convert_hf_to_gguf.py"), str(folder), "--target-model-dir", str(TARGET), "--outtype", "bf16",
                "--outfile", str(part)]
    runpy.run_path(sys.argv[0], run_name="__main__")

    new, ours, wrong = trim_mtp.Gguf(part), trim_mtp.Gguf(OUR_DFLASH), 0
    for key, value in expected(config).items():
        found = new.meta.get(key)
        wrong += found != value
        print(f"  {key} = {found}" + ("" if found == value else f"  WRONG, expected {value}"))
    if "selector_hidden.weight" not in new.tensors:
        wrong += 1
        print("  selector_hidden.weight is missing  WRONG, llama.cpp recognises a DFlash2 helper by it")
    tokens = [x.meta["tokenizer.ggml.tokens"] for x in (new, ours)]
    other = [i for i, (a, b) in enumerate(itertools.zip_longest(*tokens)) if a != b]
    print(f"  {len(tokens[0])} tokens, {len(other)} of them differ from our DFlash file {other[:5] or ''}")
    kinds = collections.Counter(kind for _, kind, _ in new.tensors.values())
    print(f"  {len(new.tensors)} tables by type (0 = F32, 30 = BF16): {dict(kinds)}")
    new.data.close()  # Windows does not rename a file that is still open
    new.file.close()
    if wrong:
        raise SystemExit(f"{wrong} settings are wrong, so the result stays in {part.name}. Do not use it")
    os.rename(part, out)
    print(f"{out}: {out.stat().st_size} bytes")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    actions = ap.add_subparsers(dest="action", required=True)
    actions.add_parser("names").add_argument("file", type=Path)
    p = actions.add_parser("rename")
    for name in ("--dflux", "--spaceb", "--out"):
        p.add_argument(name, type=Path, required=True)
    p = actions.add_parser("convert")
    p.add_argument("folder", type=Path)
    p.add_argument("out", type=Path)
    a = ap.parse_args()
    if a.action == "names":
        names(a.file)
    elif a.action == "rename":
        rename(a.dflux, a.spaceb, a.out)
    else:
        convert(a.folder, a.out)


if __name__ == "__main__":
    main()
