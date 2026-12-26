r"""Checks before a commit whether the staged files may become public. What is committed once stays in the history.

    python -I tools\check_public.py                                   what is staged
    python -I tools\check_public.py --all                             every file that git tracks
    python -I tools\check_public.py --accept PATH:LINE --why REASON   accepts what was found on that line (PATH alone: only what was
                                                                      printed without a line number)

For each finding, it prints the file, the line number and the kind, never the text itself. Exit code 0: nothing found, 1: findings,
2: not checked. After 1 or 2, do not commit. It reads the staged version of each file, not the one in the folder. Names, email
address, computer name and serial numbers come from Windows and git while it runs, so they are not in here.

What it cannot find:
- held-out prompts under another file name: nobody may open them while tuning, so there is nothing to compare with
- private facts that no pattern below describes
- answers about the news articles that exist only as token numbers, outside the JSON fields in ANSWER
"""
import argparse
import ctypes as C
import hashlib
import os
import re
import socket
import subprocess
import sys
import time
import traceback
import uuid
import winreg
from itertools import islice
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACCEPTED = ROOT / "tools/public_ok.txt"  # one accepted finding per line
MAX_BYTES = 5_000_000
PASSAGE = 8  # this many words in a row from a news article count as copied
NEVER = ("key", "held-out", "news article")  # kinds that start like this cannot be accepted
WINDOWS = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"

# Files that stay out, whatever is in them. .gitignore keeps them out as well, but "git add -f" gets past it.
PATHS = [(kind, re.compile(pattern, re.I)) for kind, pattern in (
    ("not in a public folder", r"^(?!(\.gitattributes|\.gitignore|LICENSE|README\.md|THIRD-PARTY\.md)$"
                               r"|(bench(-next|-old)?|engines|experiments|models|research|results|tools)/)"),
    ("model, engine or foreign source", r"^models/(?!MANIFEST\.md$)|^engines/(?!VERSIONS\.md$|patches/|src/ram-read/"
                                        r"|ov-export/(env\.sh|requirements\.lock\.txt)$)"),
    ("held-out prompt or answer", r"held-?out"),
    ("news article", r"(^|/)prompts/summary-[2-9]\.txt$|^research/prompt-sources/.+\.jsonl$"),
    ("key or password", r"(^|/)(\.env(\.[^/]*)?|id_(rsa|ed25519|ecdsa)|[^/]+\.(pem|key|pfx|p12|ppk))$"),
    ("temporary file", r"(^|/)((\.work|__pycache__)/.*|IN-USE\.txt|STOP|[^/]+\.(running|done|tmp|pyc))$"),
)]


def rule(kind, hints, pattern, ending=""):
    """Something to look for in files with this ending. To save time, the pattern is only tried if the text, in small letters,
    contains one of the hints. No hints: always."""
    return kind, hints.split(), re.compile(pattern), ending


RULES = [
    rule("key or password", "private", r"-----BEGIN [A-Z ]*PRIVATE KEY"),
    rule("key or password", "akia asia", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    rule("key or password", "ghp_ gho_ ghs_ ghu_ ghr_ github_pat_", r"\b(?:gh[oprsu]_|github_pat_)[A-Za-z0-9_]{20,}"),
    rule("key or password", "hf_", r"\bhf_[A-Za-z0-9]{20,}"),
    rule("key or password", "sk-", r"\bsk-[A-Za-z0-9_-]{20,}"),
    rule("key or password", "aiza", r"\bAIza[A-Za-z0-9_-]{30,}"),
    rule("key or password", "xox", r"\bxox[a-z]-[A-Za-z0-9-]{10,}"),
    rule("key or password", "eyj", r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    rule("key or password", "ssh-", r"\bssh-[a-z0-9]+ AAAA[A-Za-z0-9+/=]{20,}"),
    rule("key or password", "://", r"""://[^\s/:@"'<>]+:[^\s/@"'<>]+@"""),
    rule("key or password", "password passwd secret api_key api-key apikey access_token access-token accesstoken auth_token auth-token "
                            "authtoken",
         r"""(?i)\b(?:password|passwd|secret|api[_-]?key|(?:access|auth)[_-]?token)["']?\s*[:=]\s*["'][^"'\s]{8,}["']"""),
    rule("email address", "@",  # example.com and the endings .example, .test and .invalid never belong to anybody
         r"(?<![\w.+-])(?!git@)[\w.+-]+@(?!example\.|[\w.-]+\.(?:example|test|invalid)\b)[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}"),
    # C:\Users\..., /c/Users/..., /home/..., with any number of slashes, but not the made-up names of examples and tests
    rule("path in a user folder", r"users/ users\ home/ home\ ",
         r"(?i)(?:(?<![\w.-])|(?<![\w.-])/(?:mnt/)?[a-z])[\\/]+(?:users|home)[\\/]+"
         r"""(?!(?:public|default|jane doe|jdoe|name|you|user(?:name)?)\b|\.\.)[^\\/\s"'`<>|:*?%${}()\[\],;]{2,}"""),
    rule("serial number or device ID", "s-1-5-21-", r"S-1-5-21-\d+-\d+"),
    rule("serial number or device ID", "", r"(?<![\w:-])[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}(?![\w:-])"),
    rule("serial number or device ID", "serial",
         r"""(?i)\bserial(?:[ _-]?(?:number|no|nr))?\b[\s"'`*|]{0,6}[:=|][\s"'`*|]{0,6}(?=[A-Z-]*\d)[A-Z0-9][A-Z0-9-]{5,}"""),
    rule("log of when somebody was there", "away present", r'"user"\s*:\s*"(?:away|present)"', (".json", ".jsonl", ".txt", ".log", ".md")),
    rule("log of when somebody was there", "user", r'\A(?:[^\n]*,)?"?user"?(?=[,\r\n])', ".csv"),
    rule("log of when somebody was there", "keyboard mouse user",
         r"(?i)\blast (?:keyboard|mouse|user)[^\n]{0,20} input|\bkeyboard or mouse input"),
    rule("held-out prompt or answer", "final", r'"final"\s*:\s*true', (".json", ".jsonl")),
    rule("note about a person", "user", r"(?i)\bthe user(?:['’]s)?\b|\*\*user\*\*", ".md"),
    rule("note about who did the work", "orchestrator coordinator agent",
         r"(?i)\b(?:orchestrator|coordinator)\b|\b(?:another|other|fresh|checking|drafting|scripts|baseline) agents?\b", ".md"),
]

# In the JSON files of the tests, the name of the prompt comes before the text and the token numbers of its answer.
ANSWER = re.compile(r'"prompt"\s*:\s*"([^"\\]*)"'
                    r'|"(?:output_text|thinking_text|text|output_token_ids|token_ids)"\s*:\s*(?:"[^"]|\[\s*\d)')
ARTICLE = re.compile(r"summary-[2-9]")  # the prompts with a news article; plain "summary" is our own text
NUMBERS = re.compile(r'"\w+": -?\d{1,5}(?:\.\d+)?(?![\d.]),?')  # most of a run's record. Long numbers stay, they may be serial numbers
ESCAPE, WORD = re.compile(r"\\u([0-9a-f]{4})|\\[nrt]"), re.compile(r"[^\W_]+")


class NotChecked(Exception):
    """The reason why the check could not be done."""


# What is private on this laptop

def registry(path, name):
    """A text from the registry of Windows, or "" if it is not there."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            return str(winreg.QueryValueEx(key, name)[0]).strip()
    except OSError:
        return ""


def full_names(user):
    """The person's full name, as the sign-in and the account of Windows know it."""
    size, text, account = C.c_ulong(256), C.create_unicode_buffer(256), C.POINTER(C.c_wchar_p)()
    C.WinDLL("secur32").GetUserNameExW(3, text, C.byref(size))
    found = C.WinDLL("netapi32").NetUserGetInfo(None, C.c_wchar_p(user), 10, C.byref(account)) == 0
    return text.value, (account[3] or "") if found else ""


def serials():
    """Serial numbers and IDs of the laptop, its parts and its Windows, from the firmware's own table (SMBIOS) and the registry."""
    found = {registry(r"SOFTWARE\Microsoft\Cryptography", "MachineGuid"), registry(WINDOWS, "ProductId")}
    kernel, smbios = C.WinDLL("kernel32"), 0x52534D42  # the letters RSMB
    table = C.create_string_buffer(kernel.GetSystemFirmwareTable(smbios, 0, None, 0))
    if len(table) < 9 or kernel.GetSystemFirmwareTable(smbios, 0, table, len(table)) != len(table):
        raise NotChecked("Windows does not show the serial numbers")
    raw, at = table.raw, 8
    while at + 4 <= len(raw) and raw[at + 1] >= 4:  # one entry after the other: its kind, length and values, then its texts
        values = raw[at:at + raw[at + 1]]
        end = raw.index(b"\0\0", at + len(values))
        texts = [b"", *raw[at + len(values):end].split(b"\0")]
        for place in {1: (7,), 2: (7, 8), 3: (7, 8), 4: (32, 33), 17: (24, 25), 22: (7,)}.get(values[0], ()):
            if place < len(values) and values[place] < len(texts):  # the value is the number of a text
                found.add(texts[values[place]].decode("latin-1").strip())
        if values[0] == 1 and len(values) >= 24:
            found.add(str(uuid.UUID(bytes_le=values[8:24])))
        at = end + 2
    return {x for x in found if len(x) > 5 and len(set(x)) > 3 and re.search(r"\d", x)}  # no "Default string", no "00000000"


def find(kind, value, everyday):
    """The rule for one private value, as a whole word. An everyday word, such as the laptop's brand, only counts as the name of a
    user folder, before an @ or right after a word such as "account:"."""
    word = re.escape(value)
    pattern = rf"(?i)(?<![A-Za-z0-9]){word}(?![A-Za-z0-9])"
    if everyday:
        label = r"\b(?:user|account|author|owner|login|host|computer)(?:[ _-]?name)?"
        pattern = (rf"""(?i)(?:{label}["']?\s*[:=]\s*["']?|\b(?:users|home)[\\/]+){word}(?![A-Za-z0-9])"""
                   rf"|(?<![A-Za-z0-9]){word}@")
    return kind, [value.lower()], re.compile(pattern), ""


def private():
    """The rules for the names, the computer name and the serial numbers of this laptop, as Windows and git know them right now."""
    name, email = (git("config", "--get", f"user.{x}").decode().strip() for x in ("name", "email"))
    user, folder, host = os.environ["USERNAME"], Path(os.environ["USERPROFILE"]).name, os.environ["COMPUTERNAME"]
    names = {n.partition("@")[0].rpartition("+")[2].strip()
             for n in (name, email, user, folder, registry(WINDOWS, "RegisteredOwner"), *full_names(user))}
    names |= {part for n in names for part in re.split(r"[\W\d_]+", n) if len(part) > 3}
    brand = registry(r"HARDWARE\DESCRIPTION\System\BIOS", "SystemManufacturer")
    everyday = {brand.lower(), "admin", "owner", "user", "windows", "windows user"}
    return [find(kind, value, len(value) < 4 or value.lower() in everyday)
            for kind, values in (("name of a person or account", names), ("computer name", {host, socket.gethostname()}),
                                 ("serial number or device ID", serials()))
            for value in sorted(values) if value]


# What is staged

def git(*args, data=None):
    done = subprocess.run(["git", "-C", str(ROOT), *args], input=data, capture_output=True)
    if done.returncode:  # git's own message may name private folders, so it is not shown
        raise NotChecked(f"git {' '.join(args)} failed")
    return done.stdout


def staged(everything=False):
    """[(path, mode, blob ID)] of all staged changes, or of every file that git tracks."""
    if everything:
        rows = git("ls-files", "-s", "-z").decode("utf-8", "replace").split("\0")
        return [(path, *info.split()[:2]) for info, _, path in (row.partition("\t") for row in rows if row)]
    changes = git("diff", "--cached", "--raw", "--no-abbrev", "--no-renames", "--diff-filter=d", "-z")  # d: no deleted files
    parts = changes.decode("utf-8", "replace").split("\0")
    return [(path, info.split()[1], info.split()[3]) for info, path in zip(parts[::2], parts[1::2])]


def read(blobs):
    """{blob ID: content, or None if it is too large}. Two calls of git are enough for all files."""
    if not blobs:
        return {}
    rows = git("cat-file", "--batch-check", data="\n".join(blobs).encode() + b"\n").decode().splitlines()
    sizes = {blob: int(size) for blob, size in (row.split(" blob ") for row in rows)}
    small = [blob for blob, size in sizes.items() if size <= MAX_BYTES]
    data = git("cat-file", "--batch", data="\n".join(small).encode() + b"\n") if small else b""
    out, at = dict.fromkeys(sizes), 0
    for blob in small:  # a line with ID, kind and size, then the content and a line break
        start = data.index(b"\n", at) + 1
        end = start + sizes[blob]
        out[blob], at = data[start:end], end + 1
    return out


# The search

def matches(rules, path, text):
    """(line, kind) for every match."""
    small = text.lower()
    for kind, hints, pattern, ending in rules:
        if path.endswith(ending) and (not hints or any(h in small for h in hints)):
            line, at = 1, 0
            for m in pattern.finditer(text):
                line, at = line + text.count("\n", at, m.start()), m.start()
                yield line, kind


def runs(words):
    """Every PASSAGE words in a row."""
    return zip(*(islice(words, i, None) for i in range(PASSAGE)))


def news_articles():
    """The runs of words in the news articles among the tuning prompts."""
    files = sorted((ROOT / "bench/prompts").glob("summary-[2-9].txt"))
    if len(files) != 3:
        raise NotChecked("the three news articles are not in bench/prompts, see research/prompt-selection.md")
    return {run for f in files for run in runs(WORD.findall(f.read_text("utf-8").lower()))}


def news(path, text, articles):
    """(line, kind) for every answer about one of the news articles, and for every passage copied from one."""
    if path.endswith((".json", ".jsonl")):
        prompt = ""
        for m in ANSWER.finditer(text):
            if m[1] is not None:
                prompt = m[1]
            elif ARTICLE.fullmatch(prompt):
                yield text.count("\n", 0, m.start()) + 1, "news article: answer"
    text = ESCAPE.sub(lambda m: chr(int(m[1], 16)) if m[1] else " ", text.lower())
    if not articles.isdisjoint(runs(WORD.findall(text))):
        words = list(WORD.finditer(text))
        for i, run in enumerate(runs([m[0] for m in words])):
            if run in articles:
                yield text.count("\n", 0, words[i].start()) + 1, "news article: copied passage"


def scan(path, data, rules, articles):
    """{(line, kind)} for one staged file. Line 0 stands for its name or the whole file. data is None if the file is too large."""
    found = {(0, kind) for kind, pattern in PATHS if pattern.search(path)} | {(0, kind) for _, kind in matches(rules, path, path)}
    if data is None:
        return found | {(0, "larger than 5 MB")}
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = "\0"
    if "\0" in text:
        return found | {(0, "binary file, or not UTF-8")}
    if path.endswith((".json", ".jsonl")):  # this alone makes the check several times as fast
        text = NUMBERS.sub("", text)
    return found | {*matches(rules, path, text), *news(path, text, articles)}


def key(path, kind, text):
    """Stands for one accepted finding. It no longer fits as soon as the line changes, or the file if the whole file was accepted."""
    return hashlib.sha256("\0".join((path, kind, text.strip())).encode("utf-8", "replace")).hexdigest()[:16]


def engine_in_use():
    """Whether the program that holds engines/IN-USE.txt still exists. The harness holds it during every run. A run that was ended from outside
    leaves its *.running behind, and that alone must not stop every later commit. When in doubt, yes."""
    try:
        pid = re.search(r"\bpid (\d+)", (ROOT / "engines/IN-USE.txt").read_text("utf-8", "replace"))
    except FileNotFoundError:
        return False
    if not pid:
        return True
    tasks = subprocess.run(["tasklist", "/fi", f"PID eq {pid[1]}", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace")
    return tasks.returncode != 0 or f'"{pid[1]}"' in tasks.stdout


def main(options):
    if any((ROOT / "results/raw").glob("*.running")) and engine_in_use():
        raise NotChecked("a benchmark is running (results/raw/*.running), and nothing may run beside it")
    start, files = time.perf_counter(), staged(options.all)
    if not files:
        raise NotChecked("nothing is staged")
    secret, articles = private(), news_articles()
    accepted = {row.split()[0] for row in (ACCEPTED.read_text("utf-8") if ACCEPTED.exists() else "").splitlines() if row.strip()}
    contents, findings = read({blob for _, mode, blob in files if mode.startswith("100")}), []
    for path, mode, blob in sorted(files):
        if not mode.startswith("100"):
            findings.append((path, 0, "link or nested repository", ""))
            continue
        lines = (contents[blob] or b"").decode("utf-8-sig", "replace").split("\n")
        for line, kind in sorted(scan(path, contents[blob], RULES + secret, articles)):
            this = key(path, kind, lines[line - 1] if line else blob)
            if this not in accepted or kind.startswith(NEVER):
                findings.append((path, line, kind, this))

    if options.accept:
        path, _, line = options.accept.replace("\\", "/").partition(":")
        chosen = [f for f in findings if f[:2] == (path, int(line or 0))]
        if not chosen:
            raise NotChecked("there is no finding at this place")
        if any(kind.startswith(NEVER) or not this for _, _, kind, this in chosen):
            raise NotChecked("a finding of this kind cannot be accepted, it has to be removed")
        with open(ACCEPTED, "a", encoding="utf-8", newline="\n") as f:
            f.writelines(f"{this}  {path}  {kind}: {options.why}\n" for _, _, kind, this in chosen)
        print(f"Accepted {len(chosen)}. Now stage tools/{ACCEPTED.name} and check again.")
        return 0

    for path, line, kind, _ in findings:
        for _, _, pattern, _ in secret:
            path = pattern.sub("***", path)
        print(f"{path}:{line}: {kind}" if line else f"{path}: {kind}")
    print(f"{len(files)} files checked in {time.perf_counter() - start:.1f} s:",
          f"{len(findings)} findings, so do not commit" if findings else "nothing found")
    return 1 if findings else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--accept", metavar="PATH:LINE")
    ap.add_argument("--why", metavar="REASON")
    given = ap.parse_args()
    if bool(given.accept) != bool(given.why):
        ap.error("--accept and --why belong together")
    sys.stdout.reconfigure(errors="replace")
    try:
        sys.exit(main(given))
    except NotChecked as e:
        print(f"NOT CHECKED, so do not commit: {e}")
    except Exception as e:  # no traceback, because it could show private text
        place = [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename.endswith(Path(__file__).name)][-1]
        print(f"NOT CHECKED, so do not commit: {type(e).__name__} in line {place} of this script")
    sys.exit(2)
