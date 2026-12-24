r"""Puts the original weights of the DFlash draft into the GGUF file that we use, so that llama-quantize can compress them anew.

    python -I research\dflash_bf16.py --gguf DFLASH.gguf --original model.safetensors --out OUT.gguf

Only the large tensors of the layers and fc.weight are replaced, by the BF16 values of z-lab/Qwen3.5-9B-DFlash. Metadata,
norms, the word table (output.weight) and its token list (d2t) stay as they are, because the original has no word table:
the draft borrows the one of the main model. Compressing an already compressed file again would lose more than necessary.

Needs only the standard library. Existing files are never overwritten.
"""
import argparse
import importlib.util
import json
import mmap
import os
import struct
from pathlib import Path

spec = importlib.util.spec_from_file_location("trim_mtp", Path(__file__).resolve().parent / "trim_mtp.py")
trim_mtp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trim_mtp)
BF16 = 30
NAMES = {"attn_q": "self_attn.q_proj", "attn_k": "self_attn.k_proj", "attn_v": "self_attn.v_proj",
         "attn_output": "self_attn.o_proj", "ffn_gate": "mlp.gate_proj", "ffn_down": "mlp.down_proj", "ffn_up": "mlp.up_proj"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--gguf", "--original", "--out"):
        ap.add_argument(name, required=True)
    a = ap.parse_args()
    if os.path.exists(a.out):
        raise SystemExit(f"{a.out} exists already; nothing was changed")
    src = trim_mtp.Gguf(a.gguf)
    with open(a.original, "rb") as f:
        data = memoryview(mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ))
    n = struct.unpack("<Q", data[:8])[0]
    index = json.loads(bytes(data[8:8 + n]))

    def tensors():
        for name, (d, k, _) in src.tensors.items():
            part = name.split(".")
            if name == "fc.weight":
                old = name
            elif part[0] == "blk" and part[2] in NAMES:
                old = f"layers.{part[1]}.{NAMES[part[2]]}.weight"
            else:
                yield name, d, k, [src.bytes_of(name)]
                continue
            info = index[old]
            if info["dtype"] != "BF16" or info["shape"] != d[::-1]:
                raise SystemExit(f"{old} does not fit {name}")
            begin, end = info["data_offsets"]
            yield name, d, BF16, [data[8 + n + begin:8 + n + end]]

    trim_mtp.write(src, tensors(), a.out)
    print(a.out, os.path.getsize(a.out), "bytes")


if __name__ == "__main__":
    main()
