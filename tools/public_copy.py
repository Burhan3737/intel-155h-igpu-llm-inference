r"""Writes the public copies of the run records and tables, and the hashes of everything that stays out of the repository.

    python -I tools\public_copy.py

Run it after a test and before check_public.py. The originals stay as they are. The copies in results\public\ differ from them only in
what is left out:
- whether somebody was at the laptop, and when that or the lid changed
- the texts and token numbers of the answers about the three news articles, because the copyright of the articles is unclear

results\withheld-sha256.txt lists the SHA-256 of every file in the folders below that git ignores: the original records, the saved plans, the
news articles, the held-out prompts and so on. Whoever gets or rebuilds one of them later can check it with "sha256sum -c". The files are
only hashed, and nothing from them is shown. For models and engines, see models\MANIFEST.md and engines\VERSIONS.md.
"""
import csv
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDERS = ("bench", "bench-next", "bench-old", "experiments", "research", "results")
SOURCES = ("raw/*.json", "summary-*.csv", "first-session/*_log.csv", "first-session/*_session.json", "patches/*/conditions.csv",
           "drafting-ideas/e015.json", "feasibility/dflux-7-tuning.json")
ARTICLE = re.compile(r"summary-[2-9]")  # the prompts with a news article; plain "summary" is our own text
TEMPORARY = re.compile(r"(^|/)(__pycache__|\.work)/|(^|/)(STOP|IN-USE\.txt)$|\.(running|done|tmp|pyc)$")
LEFT_OUT = "whether somebody was at the laptop and when the lid moved; texts and token numbers of the answers about news articles"


def record(text, sha256):
    """The public copy of a JSON record, or None for a run on held-out prompts."""
    rec = json.loads(text)
    if rec.get("final"):
        return None
    rec.pop("changes", None)
    if isinstance(rec.get("laptop"), dict):
        rec["laptop"] = {k: v for k, v in rec["laptop"].items() if k not in ("user", "changes")}
    for answer in rec.get("repetitions", []) + rec.get("answers", []):
        if ARTICLE.fullmatch(answer["prompt"]):
            for k in [k for k in answer if re.search("text|token_ids", k) and not k.endswith("sha256")]:
                del answer[k]
    rec["public_copy"] = {"original_sha256": sha256, "left_out": LEFT_OUT}
    return json.dumps(rec, indent=1, ensure_ascii=False) + "\n"


def table(text):
    """A CSV table without the column "user", or None if it has none, because then the original can be public."""
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if "user" not in rows[0]:
        return None
    at, out = rows[0].index("user"), io.StringIO(newline="")
    csv.writer(out, lineterminator="\r\n" if "\r\n" in text else "\n").writerows(row[:at] + row[at + 1:] for row in rows)
    return out.getvalue()


def withheld():
    """The files in FOLDERS that git ignores, without the temporary ones."""
    names = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", *FOLDERS],
                           capture_output=True, check=True).stdout.decode("utf-8").split("\0")
    return sorted(name for name in names if name and not TEMPORARY.search(name))


def main():
    results, copies = ROOT / "results", 0
    for source in sorted(path for pattern in SOURCES for path in results.glob(pattern)):
        data = source.read_bytes()
        text = data.decode("utf-8")
        copy = record(text, hashlib.sha256(data).hexdigest()) if source.suffix == ".json" else table(text)
        if copy is not None:
            target = results / "public" / source.relative_to(results)
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists() or target.read_bytes() != copy.encode("utf-8"):
                target.write_bytes(copy.encode("utf-8"))
            copies += 1
    lines = [f"{hashlib.sha256((ROOT / name).read_bytes()).hexdigest()}  {name}\n" for name in withheld()]
    (results / "withheld-sha256.txt").write_bytes("".join(lines).encode("utf-8"))
    print(f"{copies} public copies in results/public, {len(lines)} hashes of withheld files in results/withheld-sha256.txt")


if __name__ == "__main__":
    main()
