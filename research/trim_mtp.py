r"""Makes a smaller copy of an MTP-only or DFlash GGUF file by keeping only part of its word table.

    python -I research\trim_mtp.py --mtp IN.gguf --out OUT.gguf --rows-from DFLASH.gguf
    python -I research\trim_mtp.py --mtp IN.gguf --out OUT.gguf --public-lists en32 code32

Or gives a helper without a word table a short one:

    python -I research\trim_mtp.py --mtp IN.gguf --out OUT.gguf --table-from DFLASH.gguf

The word table (tensor output.weight) has one row per token, 248,320 in all, and every MTP guess reads all of it.
The copy keeps the chosen rows bit for bit and adds the tensor d2t, which says which token each row stands for.
llama.cpp b13683 loads such a file without any flag (src/models/qwen35.cpp, lines 40-47). Everything else is copied
unchanged. The main model still checks every guess with its own full table. If the input is already trimmed, only rows that
it still has can be kept.

Where the row lists come from, never from our own prompts or answers:
- --rows-from: the d2t list inside another draft file for the same tokenizer
- --public-lists: lists published with llama.cpp pull request #31031, downloaded and checked against known hashes

--table-from is for helpers such as DFlux that have no word table and read the 9B's full one for every round of guesses. The
copy gets the short table of our DFlash file and its token list, both unchanged. The rows in it are the 9B's own, compressed a
little more, so the scores stay nearly the same, for fewer tokens. llama.cpp loads this without a flag, too
(src/models/dflash.cpp).

Needs only the standard library. Existing files are never overwritten.
"""
import argparse
import hashlib
import io
import json
import mmap
import os
import struct
import sys
import urllib.request
import zipfile

LISTS_URL = "https://github.com/user-attachments/files/33864076/qwen_draft_vocab_lists.zip"
LISTS_SHA256 = {"en32": "765093c516f0e667090b0a269791d6d41eab017d8d0d151235ed8e293cb25053",
                "code32": "7e709c097ab59c0d856e5a6b82dc2d6739d0ed6a75ec030d3deb491a7e6457b9",
                "mix32": "878f807707a6be46b07100260be125869e59a4471e22d97d4251eefa6f19aad7",
                "mix48": "24de5f8df5bcf7baba5728a71572b85fcc069a4f7a7be38636216639b03d414f"}
SCALARS = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
STRING, ARRAY, I64 = 8, 9, 27
BLOCKS = {0: (1, 4), 1: (1, 2), 2: (32, 18), 8: (32, 34), 10: (256, 84), 11: (256, 110), 12: (256, 144), 14: (256, 210),
          I64: (1, 8), 30: (1, 2)}  # type: weights per block, bytes per block
CONTROL = 3  # token type of special tokens such as the end of an answer
TABLE = ["output.weight", "d2t"]  # the word table, and which token each of its rows stands for


class Gguf:
    """The header of a GGUF file, and access to the bytes of its tensors."""

    def __init__(self, path):
        self.file = open(path, "rb")
        self.data = mmap.mmap(self.file.fileno(), 0, access=mmap.ACCESS_READ)
        if self.data[:4] != b"GGUF":
            raise SystemExit(f"{path} is not a GGUF file")
        self.at = 4
        self.version, n_tensors, self.n_kv = self.take("I"), self.take("Q"), self.take("Q")
        start, self.meta = self.at, {}
        for _ in range(self.n_kv):
            key = self.text()
            self.meta[key] = self.value(self.take("I"))
        self.raw_meta = self.data[start:self.at]
        self.tensors = {}
        for _ in range(n_tensors):
            name = self.text()
            dims = [self.take("Q") for _ in range(self.take("I"))]
            self.tensors[name] = (dims, self.take("I"), self.take("Q"))
        self.align = self.meta.get("general.alignment", 32)
        self.base = padded(self.at, self.align)

    def take(self, code):
        size = struct.calcsize("<" + code)
        self.at += size
        return struct.unpack_from("<" + code, self.data, self.at - size)[0]

    def text(self):
        n = self.take("Q")
        self.at += n
        return self.data[self.at - n:self.at].decode("utf-8", "replace")

    def value(self, kind):
        if kind == STRING:
            return self.text()
        if kind != ARRAY:
            return self.take(SCALARS[kind])
        kind, n = self.take("I"), self.take("Q")
        if kind == STRING:
            return [self.text() for _ in range(n)]
        code = f"<{n}{SCALARS[kind]}"
        self.at += struct.calcsize(code)
        return list(struct.unpack_from(code, self.data, self.at - struct.calcsize(code)))

    def bytes_of(self, name):
        dims, kind, offset = self.tensors[name]
        start = self.base + offset
        return memoryview(self.data)[start:start + size_of(dims, kind)]


def padded(n, align):
    return (n + align - 1) // align * align


def size_of(dims, kind):
    if kind not in BLOCKS:
        raise SystemExit(f"tensor type {kind} is not supported by this script")
    count = 1
    for d in dims:
        count *= d
    weights, size = BLOCKS[kind]
    return count // weights * size


def public_lists(names):
    with urllib.request.urlopen(LISTS_URL, timeout=60) as r:
        archive = zipfile.ZipFile(io.BytesIO(r.read()))
    rows = set()
    for name in names:
        raw = archive.read(f"{name}.json")
        if hashlib.sha256(raw).hexdigest() != LISTS_SHA256[name]:
            raise SystemExit(f"{name}.json differs from the published version")
        rows |= set(json.loads(raw))
    return rows


def places(src):
    """Which row of the source's table belongs to which token."""
    if "d2t" not in src.tensors:
        return range(src.tensors["output.weight"][0][1])
    return {token: i for i, token in enumerate(struct.unpack(f"<{src.tensors['d2t'][0][0]}q", src.bytes_of("d2t")))}


def trimmed(src, rows):
    """The tensors of the copy: the chosen rows of output.weight, d2t, and everything else unchanged."""
    dims, kind, _ = src.tensors["output.weight"]
    row, table, place = size_of([dims[0]], kind), src.bytes_of("output.weight"), places(src)
    for name, (d, k, _) in src.tensors.items():
        if name == "output.weight":
            yield name, [d[0], len(rows)], k, (table[place[r] * row:(place[r] + 1) * row] for r in rows)
        elif name != "d2t":
            yield name, d, k, [src.bytes_of(name)]
    yield "d2t", [len(rows)], I64, [struct.pack(f"<{len(rows)}q", *rows)]


def write(src, tensors, out):
    """Writes a GGUF file with the metadata of src and the given tensors: name, dimensions, type, pieces of content."""
    plan, header, offset = list(tensors), bytearray(), 0
    for name, d, k, _ in plan:
        raw = name.encode()
        header += struct.pack("<Q", len(raw)) + raw + struct.pack(f"<I{len(d)}QIQ", len(d), *d, k, offset)
        offset = padded(offset + size_of(d, k), src.align)
    start = b"GGUF" + struct.pack("<IQQ", src.version, len(plan), src.n_kv) + src.raw_meta + header

    tmp = out + ".part"
    with open(tmp, "xb") as f:
        f.write(start + bytes(padded(len(start), src.align) - len(start)))
        for _, d, k, pieces in plan:
            for piece in pieces:
                f.write(piece)
            size = size_of(d, k)
            f.write(bytes(padded(size, src.align) - size))
    os.rename(tmp, out)


def check(src, rows, out):
    """Reads the new file back and compares every tensor with its source."""
    new = Gguf(out)
    row = size_of([src.tensors["output.weight"][0][0]], src.tensors["output.weight"][1])
    old_table, new_table, place = src.bytes_of("output.weight"), new.bytes_of("output.weight"), places(src)
    ok = new.raw_meta == src.raw_meta and set(new.tensors) == {*src.tensors, "d2t"}
    ok &= struct.unpack(f"<{len(rows)}q", new.bytes_of("d2t")) == tuple(rows)
    ok &= all(new_table[i * row:(i + 1) * row] == old_table[place[r] * row:(place[r] + 1) * row] for i, r in enumerate(rows))
    ok &= all(new.bytes_of(n) == src.bytes_of(n) for n in src.tensors if n not in ("output.weight", "d2t"))
    return ok


def with_table(src, donor):
    """The tensors of the copy: all of src, then the word table and the token list of the donor."""
    for file, names in ((src, list(src.tensors)), (donor, TABLE)):
        for name in names:
            d, k, _ = file.tensors[name]
            yield name, d, k, [file.bytes_of(name)]


def add_table(src, donor, out):
    """Writes the copy for --table-from, reads it back and compares it with both sources."""
    if any(name in src.tensors for name in TABLE):
        raise SystemExit("the file to copy already has a word table of its own")
    if any(name not in donor.tensors for name in TABLE) or donor.tensors["d2t"][1] != I64:
        raise SystemExit("the other file has no short word table with a token list that llama.cpp can use")
    if donor.meta["tokenizer.ggml.tokens"] != src.meta["tokenizer.ggml.tokens"]:
        raise SystemExit("the two files do not share the same tokens")
    width, rows = donor.tensors["output.weight"][0]
    if width != src.meta[src.meta["general.architecture"] + ".embedding_length"] or donor.tensors["d2t"][0] != [rows]:
        raise SystemExit("the word table does not fit")
    write(src, with_table(src, donor), out)
    new = Gguf(out)
    ok = new.raw_meta == src.raw_meta and list(new.tensors) == [*src.tensors, *TABLE]
    ok = ok and all(new.bytes_of(n) == (donor if n in TABLE else src).bytes_of(n) for n in new.tensors)
    return ok, {"rows": rows, "table_mb": round(size_of(*donor.tensors["output.weight"][:2]) / 1e6, 1)}


def finish(out, ok, about):
    """Deletes a copy that does not match its source. Otherwise prints what is worth noting in models/MANIFEST.md."""
    if not ok:
        os.remove(out)
        raise SystemExit("the copy did not match its source and was deleted")
    digest = hashlib.sha256()
    with open(out, "rb") as f:
        while block := f.read(1 << 22):
            digest.update(block)
    print(json.dumps({"file": os.path.basename(out), "bytes": os.path.getsize(out), "sha256": digest.hexdigest(), **about}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mtp", required=True, help="the helper file to copy")
    ap.add_argument("--out", required=True)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--rows-from", help="a draft GGUF for the same tokenizer that contains a d2t list")
    source.add_argument("--public-lists", nargs="+", choices=sorted(LISTS_SHA256))
    source.add_argument("--table-from", help="a draft GGUF for the same 9B whose short word table is to be added")
    a = ap.parse_args()
    if os.path.exists(a.out):
        raise SystemExit(f"{a.out} exists already; nothing was changed")

    src = Gguf(a.mtp)
    if a.table_from:
        return finish(a.out, *add_table(src, Gguf(a.table_from), a.out))
    n_vocab = len(src.meta["tokenizer.ggml.tokens"])
    if a.rows_from:
        donor = Gguf(a.rows_from)
        if donor.meta["tokenizer.ggml.tokens"] != src.meta["tokenizer.ggml.tokens"]:
            raise SystemExit("the two files do not share the same tokens")
        dims, kind, _ = donor.tensors["d2t"]
        chosen = set(struct.unpack(f"<{dims[0]}{'q' if kind == I64 else 'i'}", donor.bytes_of("d2t")))
    else:
        chosen = public_lists(a.public_lists)
    ends = {src.meta[k] for k in ("tokenizer.ggml.eos_token_id", "tokenizer.ggml.eot_token_id") if k in src.meta}
    special = {i for i, t in enumerate(src.meta["tokenizer.ggml.token_type"]) if t == CONTROL}
    wanted = sorted(chosen | ends)
    if wanted[0] < 0 or wanted[-1] >= n_vocab:
        raise SystemExit("the list contains tokens that this model does not have")
    available = places(src)
    rows = [t for t in wanted if t in available]

    write(src, trimmed(src, rows), a.out)
    finish(a.out, check(src, rows, a.out), {
        "rows": len(rows), "wanted_but_already_gone": len(wanted) - len(rows), "end_tokens_added": sorted(ends - chosen),
        "special_tokens_missing": len(special - set(rows)), "table_mb": round(len(rows) * size_of(
            [src.tensors["output.weight"][0][0]], src.tensors["output.weight"][1]) / 1e6, 1)})


if __name__ == "__main__":
    sys.exit(main())
