r"""Checks that the public pages say what the measured results say. tools/claims.toml holds the list of facts.

    python -I tools\check_claims.py                          the staged version of every file, as the next commit would have it
    python -I tools\check_claims.py --all                    the files as they are in the working folder
    python -I tools\check_claims.py --checked ID --why TEXT  after reading again: ID is one ledger row (E150), one source file of claims
                                                             or one detail page, TEXT says what was compared. It first prints the
                                                             changes since HEAD and the page lines concerned.

Exit code 0: nothing found. 1: findings, or the check could not be done.

Four things are compared:
- claims: a text in a source file or ledger row, and the texts that have to stand on the pages because of it
- figures in README.md: each one has to be covered by a claim or an exception
- changes: every finished ledger row, every source file of a claim and every detail page has a stored fingerprint (hash)
- every finished ledger row is named on a page or listed, and every relative link leads somewhere
Spaces, line breaks, table padding and bold make no difference.

Left open on purpose, it cannot find:
- figures written as words ("four times", "half the wait")
- what a sentence means: it can say the wrong thing around a right figure
- merges and cherry-picks, for which git does not run the hook
"""
import argparse
import datetime
import difflib
import functools
import hashlib
import json
import posixpath
import re
import subprocess
import sys
import time
import tomllib
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
CLAIMS = "tools/claims.toml"
LEDGER = "experiments/LEDGER.md"
README = "README.md"
PAGES = (README, "results/README.md", "engines/patches/README.md", "experiments/NEGATIVE_RESULTS.md")
LINKED = (*PAGES, "experiments/PROGRESS.md")  # their links are checked, too

DETAIL = PAGES[1:]  # README.md needs no fingerprint, because each of its figures has to be covered

KEYS = {"claim": ({"id", "source", "says", "pages"}, {"row"}),
        "exception": ({"text", "why"}, {"times"}),
        "not_on_pages": ({"rows", "why"}, set())}
WRITTEN = "# ---- Written by check_claims.py --checked. Do not edit below this line. ----"
SHORTEST_REASON = 15
LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)|^ {0,3}\[[^\]]+\]:\s*(\S+)", re.M)
FIGURE = re.compile(r"\d+(?:[.,]\d+)*")
# Not figures: targets of links, numbers of list items, and names with a number in them (E128, b13683, Qwen3.5-9B, EAGLE-3)
NOT_A_FIGURE = re.compile(r"(?<=\])\([^)\n]*\)|^[ \t]*\d+\.(?=[ \t])|\b(?:[A-Za-z_]+\d[\w.\-]*|[A-Z]{2,}-\d+)", re.M)


class Stop(Exception):
    """The reason why the check could not be done."""


# The files

def git(*args, data=None):
    done = subprocess.run(["git", "-C", str(ROOT), *args], input=data, capture_output=True)
    if done.returncode:
        raise Stop(f"git {args[0]} failed")
    return done.stdout


class Files:
    """Reads either the staged version of the files (git's index) or the working folder."""

    def __init__(self, folder):
        self.folder, self.cache = folder, {}
        if not folder:
            rows = git("ls-files", "-s", "-z").decode("utf-8", "replace").split("\0")
            self.blobs = {path: info.split()[1] for info, _, path in (row.partition("\t") for row in rows if row)}
            self.dirs = {p[:i] for p in self.blobs for i, c in enumerate(p) if c == "/"} | {"", "."}

    def exists(self, path):
        if self.folder:
            return (ROOT / path).exists()
        return path in self.blobs or path in self.dirs

    def load(self, paths):
        """Reads these files in one go. A file that is not there gives None."""
        new = [p for p in dict.fromkeys(paths) if p not in self.cache]
        if self.folder:
            raw = {p: (ROOT / p).read_bytes() if (ROOT / p).is_file() else None for p in new}
        else:
            raw = dict.fromkeys(new)
            there = [p for p in new if p in self.blobs]
            data = git("cat-file", "--batch", data="".join(self.blobs[p] + "\n" for p in there).encode()) if there else b""
            at = 0
            for p in there:  # a line with ID, kind and size, then the content and a line break
                start = data.index(b"\n", at) + 1
                end = start + int(data[at:start].split()[2])
                raw[p], at = data[start:end], end + 1
        for p, content in raw.items():
            self.cache[p] = None if content is None else content.decode("utf-8-sig", "replace").replace("\r\n", "\n")

    def read(self, path):
        self.load([path])
        return self.cache[path]


# Text

@functools.lru_cache(maxsize=2048)
def normalise(text):
    """(the text without bold, with single spaces and no table padding; for each of its characters the place in the text)"""
    out, origin = [], []
    for m in re.finditer(r"\*\*|\s*\|\s*|\s+|-{3,}|[^\s|*\-]+|.", text):
        part = m[0]
        if part == "**":
            continue
        if "|" in part:
            part = "|"
        elif part.isspace():
            part = " "
        elif part.startswith("---"):  # the line under the head of a table
            part = "---"
        out.append(part)
        start = m.start() + (m[0].index("|") if part == "|" else 0)
        origin.extend(range(start, start + len(part)))
    return "".join(out), origin


def plain(text):
    return normalise(text)[0].strip()


def line_at(text, at):
    """The line in text of the character at this place of the normalised text."""
    origin = normalise(text)[1]
    return line_of(text, origin[min(at, len(origin) - 1)]) if origin else 1


def line_of(text, at):
    return text.count("\n", 0, at) + 1


def places(text, wanted):
    """Where wanted stands, as places in the normalised text. A number at its start or end must not be part of a longer number:
    2x is not in 3.2x."""
    wanted = plain(wanted)
    pattern = re.escape(wanted)
    if wanted[:1].isdigit():
        pattern = r"(?<!\d)(?<!\d[.,])" + pattern
    if wanted[-1:].isdigit():
        pattern += r"(?![.,]?\d)"
    return [m.span() for m in re.finditer(pattern, normalise(text)[0])]


def nearest(text, wanted):
    """(line, what stands there) of a place that reads like wanted but has other figures, else of the most similar line."""
    wanted = plain(wanted)
    pattern = r"\d+(?:[.,]\d+)*".join(re.escape(part) for part in FIGURE.split(wanted))
    for m in re.finditer(pattern, normalise(text)[0]):
        if m[0] != wanted:
            return line_at(text, m.start()), m[0]
    words = set(re.findall(r"[A-Za-z]{3,}", wanted))
    lines = text.split("\n")
    best = max(range(len(lines)), key=lambda i: len(words & set(re.findall(r"[A-Za-z]{3,}", lines[i]))))
    return (best + 1, None) if words & set(re.findall(r"[A-Za-z]{3,}", lines[best])) else (1, None)


def ledger_rows(text):
    """({ID: (line, result, verdict)}, [(line, what is wrong)] for the lines that should be rows and cannot be read)"""
    rows, wrong = {}, []
    for number, line in enumerate((text or "").split("\n"), 1):
        if not re.match(r"\s*\|\s*(\*\*)?E\d", line):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
        if len(cells) != 9 or not re.fullmatch(r"E\d+", cells[0]) or not line.startswith("| E"):
            wrong.append((number, "this row cannot be read: it needs 9 cells, starts with \"| E\" and has only the number in the "
                                  "first cell. Correct it."))
        elif cells[0] in rows:
            wrong.append((number, f"{cells[0]} is already in line {rows[cells[0]][0]}. Give the new row its own number."))
        else:
            rows[cells[0]] = (number, cells[4], cells[5])
    return rows, wrong


def is_open(result):
    """Whether the row has no result yet."""
    text = result.strip("*_ .-–—")
    if text.lower().startswith("no result yet"):
        return not FIGURE.search(NOT_A_FIGURE.sub(" ", text))
    return text.lower() in ("", "not run yet", "open", "running", "planned", "postponed", "no speed yet")


def row_state(result, verdict):
    return digest(plain(result) + "\n" + plain(verdict))


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# The list of claims

def load_claims(files):
    text = files.read(CLAIMS)
    if text is None:
        raise Stop(f"{CLAIMS} is not there" + ("" if files.folder else " in the staged files (git add it)"))
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise Stop(f"{CLAIMS} cannot be read: {e}")
    checked = data.pop("checked", {})
    seen = set()
    for table, entries in data.items():
        if table not in KEYS:
            raise Stop(f"{CLAIMS}: unknown table [[{table}]]")
        needed, optional = KEYS[table]
        for number, entry in enumerate(entries, 1):
            name = f"{CLAIMS}: [[{table}]] number {number} ({entry.get('id') or entry.get('text') or entry.get('why')})"
            if not needed <= set(entry) <= needed | optional:
                raise Stop(f"{name} needs {sorted(needed)} and may have {sorted(optional)}")
            if not all(entry[k] for k in needed):
                raise Stop(f"{name} has an empty value")
            if table == "claim":
                if entry["id"] in seen:
                    raise Stop(f"{name}: this id is used twice")
                seen.add(entry["id"])
                if re.fullmatch(r"E\d+|.*\.md", entry["id"]):
                    raise Stop(f"{name}: the id of a claim is not a row number or a file name")
                if ("row" in entry) != (entry["source"] == LEDGER):
                    raise Stop(f"{name}: a claim has a row if and only if its source is {LEDGER}")
                if set(entry["pages"]) - set(PAGES):
                    raise Stop(f"{name}: pages are {', '.join(PAGES)}")
    data["checked"] = checked
    return text, data


def uncovered(text, covering):
    """(place in the text, figure) for every figure that none of the covering texts holds."""
    norm, origin = normalise(text)
    covered = [span for part in covering for span in places(text, part)]
    hidden = {i for m in NOT_A_FIGURE.finditer(text) for i in range(*m.span())}
    for m in FIGURE.finditer(norm):
        if origin[m.start()] not in hidden and not any(a <= m.start() and m.end() <= b for a, b in covered):
            yield origin[m.start()], m[0]


def claim_texts(claims, page):
    return [part for c in claims for part in c["pages"].get(page, [])]


def source_finding(files, claim, rows):
    """(file, line, what is wrong) if the source of the claim no longer contains its text, else None."""
    ident, source, says = claim["id"], claim["source"], claim["says"]
    text = files.read(source)
    if text is None:
        return source, 1, f"[{ident}] the source file is not there. Point the claim to the right file in {CLAIMS}."
    if "row" in claim:
        row = rows.get(claim["row"])
        if not row:
            return source, 1, f"[{ident}] row {claim['row']} is not there. Ledger rows are never deleted: restore it."
        line, result, verdict = row
        if places(result, says) or places(verdict, says):
            return None
        return (source, line, f'[{ident}] row {claim["row"]} no longer says "{says}". Correct the pages from the row, then says '
                              f"and pages of this claim in {CLAIMS}.")
    if places(text, says):
        return None
    return (source, nearest(text, says)[0], f'[{ident}] the source no longer says "{says}". Correct the pages from the source, '
                                            f"then says and pages of this claim in {CLAIMS}.")


def page_findings(files, claim):
    ident = claim["id"]
    for page in claim["pages"]:
        text = files.read(page)
        if text is None:
            yield page, 1, f"[{ident}] the page is not there. Restore it."
            continue
        for part in claim["pages"][page]:
            if not places(text, part):
                line, there = nearest(text, part)
                other = f' Here stands "{there}".' if there else ""
                yield (page, line, f'[{ident}] "{part}" is not on the page.{other} Put back the figure of {claim["source"]}, '
                                   f"or change the claim in {CLAIMS}.")


def again(ident):
    return rf'then run: python -I tools\check_claims.py --checked {ident} --why "what you compared"'


def claim_findings(files, claims, checked, rows):
    sources = {}  # source file -> its claims that still find their text there
    for claim in claims:
        finding = source_finding(files, claim, rows)
        if finding:
            yield finding
        elif "row" not in claim:  # rows have their own fingerprint, see row_findings
            sources.setdefault(claim["source"], []).append(claim)
        yield from page_findings(files, claim)
    for source, own in sources.items():
        text, record = files.read(source), checked.get(source, {})
        if record.get("hash") == digest(plain(text)):
            continue
        since = f"has changed since it was checked on {record['date']}" if "date" in record else "was never checked"
        pages = sorted({page for c in own for page in c["pages"]})
        yield (source, line_at(text, places(text, own[0]["says"])[0][0]),
               f"[{', '.join(c['id'] for c in own)}] this file {since}. Read it and {', '.join(pages)}, correct what is wrong, "
               f"{again(source)}")


def unused_findings(claims, checked, listing):
    """Entries under [checked] that belong to nothing any more. Missing ledger rows are reported by row_findings."""
    used = {c["source"] for c in claims if "row" not in c} | set(DETAIL)
    for ident in checked:
        if ident not in used and not re.fullmatch(r"E\d+", ident):
            line = line_of(listing, max(listing.find(json.dumps(ident) + " = "), 0))
            yield (CLAIMS, line, f"[checked] holds {ident}, which no claim, ledger row or detail page uses any more. If its claims "
                                 "were deleted by mistake, put them back, else delete this line.")


def row_findings(files, claims, checked, rows):
    pages = {page: files.read(page) or "" for page in PAGES}
    for ident, (line, result, verdict) in rows.items():
        record = checked.get(ident)
        if record is None and is_open(result) or record and record.get("hash") == row_state(result, verdict):
            continue
        on = [p for p in PAGES if re.search(rf"\b{ident}\b", pages[p]) or any(p in c["pages"] for c in claims if c.get("row") == ident)]
        since = f"has changed since it was checked on {record['date']}" if record else "has a result and was never checked"
        yield (LEDGER, line, f"row {ident} {since}. It appears on: {', '.join(on) or 'no page'}. Compare, correct what is wrong, "
                             f"{again(ident)}")
    for ident in checked:
        if re.fullmatch(r"E\d+", ident) and ident not in rows:
            yield LEDGER, 1, f"row {ident} was checked before and is not there. Ledger rows are never deleted: restore it."


def number_hashes(text):
    """{fingerprint: line number} for the lines that hold a figure."""
    return {digest(plain(line))[:8]: (number, line) for number, line in enumerate(text.split("\n"), 1) if FIGURE.search(line)}


def detail_findings(files, claims, checked):
    for page in DETAIL:
        text = files.read(page)
        record = checked.get(page, {})
        if text is None or record.get("hash") == digest(plain(text)):
            continue
        known = set(record.get("lines", "").split())
        bare = {line_of(text, at) for at, _ in uncovered(text, claim_texts(claims, page))}
        changed = [(n, line) for h, (n, line) in number_hashes(text).items() if h not in known and n in bare]
        since = f"has changed since it was checked on {record['date']}" if record else "was never checked"
        yield (page, changed[0][0] if changed else 1, f"this page {since}. Compare it with the results, {again(page)}")
        for number, line in changed:
            yield page, number, f"changed line with figures that no claim covers: {line.strip()[:150]}"


def readme_findings(files, claims, exceptions):
    text = files.read(README)
    if text is None:
        yield README, 1, "the page is not there. Restore it."
        return
    for entry in exceptions:
        found, times = places(text, entry["text"]), entry.get("times", 1)
        if len(found) != times:
            line = line_at(text, found[-1][0]) if found else nearest(text, entry["text"])[0]
            yield (README, line, f'the exception "{entry["text"]}" stands {len(found)} times, {CLAIMS} allows {times}. If the new '
                                 f"place is no result either, change times, else add a [[claim]].")
    for at, figure in uncovered(text, [e["text"] for e in exceptions] + claim_texts(claims, README)):
        line = line_of(text, at)
        around = text.split("\n")[line - 1]
        column = at - (text.rfind("\n", 0, at) + 1)
        yield (README, line, f'no claim and no exception covers {figure} in "...{around[max(0, column - 30):column + 30]}...". '
                             f"A result needs a [[claim]] in {CLAIMS}, a version, size, date or setting an [[exception]].")


def ledger_findings(files, data, listing, rows, unread):
    for line, what in unread:
        yield LEDGER, line, what
    if not rows:
        yield LEDGER, 1, "no rows found. Restore the table."
        return
    named = {ident for page in PAGES for ident in re.findall(r"\bE\d+\b", files.read(page) or "")}
    listed = {ident for entry in data.get("not_on_pages", []) for ident in entry["rows"]}
    for ident in sorted(listed - set(rows)):
        yield CLAIMS, line_of(listing, max(listing.find(f'"{ident}"'), 0)), f"not_on_pages names {ident}, which is no ledger row. Remove it."
    for ident, (line, result, verdict) in rows.items():
        if not is_open(result) and ident not in named | listed:
            yield (LEDGER, line, f"{ident} has a result, but no page names it. Name it on a page, with a [[claim]] for its figure, "
                                 f"or add it to a [[not_on_pages]] list in {CLAIMS} with the reason.")


# Links

def outside_code(text):
    """The text with code blocks and code in a line blanked, with the same line numbers."""
    blank = lambda m: re.sub(r"[^\n]", " ", m[0])
    text = re.sub(r"^[ \t]*(```|~~~).*?^[ \t]*\1[ \t]*$", blank, text, flags=re.M | re.S)
    return re.sub(r"`[^`\n]*`", blank, text)


def anchors(text):
    """The anchors that GitHub makes from the headings, and those written by hand."""
    found, times = set(re.findall(r"<a\s+(?:name|id)=\"([^\"]+)\"", text)), Counter()
    fenced = False
    for line in text.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        m = None if fenced else re.match(r" {0,3}#{1,6}\s+(.*?)(?:\s+#+)?\s*$", line)
        if m:
            title = re.sub(r"!?\[([^\]]*)\]\([^)]*\)|<[^>]+>|[`*]", r"\1", m[1])
            slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
            found.add(f"{slug}-{times[slug]}" if times[slug] else slug)
            times[slug] += 1
    return found


def link_findings(files):
    links = []
    for page in LINKED:
        text = files.read(page)
        if text is None:
            yield page, 1, "the page is not there. Restore it."
            continue
        plain = outside_code(text)
        for m in LINK.finditer(plain):
            target = m[1] or m[2]
            if not re.match(r"[A-Za-z][\w+.\-]*:|//", target):
                path, _, anchor = target.partition("#")
                path = posixpath.normpath(posixpath.join(posixpath.dirname(page), unquote(path))) if path else page
                links.append((page, line_of(plain, m.start()), target, path, unquote(anchor)))
    files.load([path for *_, path, anchor in links if anchor and path.endswith(".md") and files.exists(path)])
    for page, line, target, path, anchor in links:
        if path.startswith(("..", "/")) or not files.exists(path):
            yield page, line, f"the link {target} leads to no file. Correct it, or add the file to the commit."
        elif anchor and path.endswith(".md") and anchor not in anchors(files.read(path) or ""):
            yield page, line, f"the link {target} names a heading that {path} does not have. Correct the anchor."


# All of it

def check(files):
    """[(file, line, what is wrong and what to do)]"""
    listing, data = load_claims(files)
    claims, checked = data.get("claim", []), data["checked"]
    files.load([*LINKED, LEDGER, *(c["source"] for c in claims)])
    rows, unread = ledger_rows(files.read(LEDGER))
    return [*claim_findings(files, claims, checked, rows),
            *row_findings(files, claims, checked, rows),
            *detail_findings(files, claims, checked),
            *unused_findings(claims, checked, listing),
            *readme_findings(files, claims, data.get("exception", [])),
            *ledger_findings(files, data, listing, rows, unread),
            *link_findings(files)]


def write_checked(checked):
    """Writes the block at the end of claims.toml again."""
    path = ROOT / CLAIMS
    head = path.read_bytes().decode("utf-8").split(WRITTEN)[0].rstrip()
    q = functools.partial(json.dumps, ensure_ascii=False)
    lines = [f"{q(ident)} = {{ {', '.join(f'{k} = {q(v)}' for k, v in record.items())} }}" for ident, record in sorted(checked.items())]
    path.write_bytes("\n".join([head, "", WRITTEN, "[checked]", *lines, ""]).encode("utf-8"))


def before(path):
    """The file as it is in HEAD, or None."""
    try:
        return git("show", f"HEAD:./{path}").decode("utf-8-sig", "replace").replace("\r\n", "\n")
    except Stop:
        return None


def show(files, ident, concerned, rows):
    """Prints what --checked is about to accept."""
    row = ident in rows
    path = LEDGER if row else ident
    old, new = before(path), files.read(path)
    print(f"--- {ident}: changes since HEAD")
    if row:
        was = ledger_rows(old)[0].get(ident)
        if was is None:
            print("not in HEAD yet")
        elif was[1:] == rows[ident][1:]:
            print("no change in result and verdict")
        for sign, cells in (("-", was), ("+", rows[ident])):
            if cells and (was is None or was[1:] != rows[ident][1:]):
                print(f"{sign} result: {cells[1]}\n{sign} verdict: {cells[2]}")
    elif old is None:
        print("not in HEAD yet")
    else:
        lines = [s for s in difflib.unified_diff(old.split("\n"), new.split("\n"), n=0, lineterm="")][2:]
        print("\n".join(lines) or "no change")
    if ident in DETAIL:
        return
    print("--- page lines that name it or carry its claims")
    for page in PAGES:
        text = files.read(page) or ""
        lines = text.split("\n")
        name = rf"\b{ident}\b" if row else re.escape(posixpath.relpath(ident, posixpath.dirname(page) or "."))
        found = {n for n, line in enumerate(lines, 1) if re.search(name, line)}
        for claim in concerned:
            for part in claim["pages"].get(page, []):
                for start, end in places(text, part):
                    found.update(range(line_at(text, start), line_at(text, end - 1) + 1))
        for n in sorted(found):
            print(f"{page}:{n}: {lines[n - 1]}")


def mark_checked(ident, why):
    """Stores the fingerprint of one ledger row, source file or detail page, if pages and source agree with the claims on it."""
    why = " ".join((why or "").split())
    if len(why) < SHORTEST_REASON:
        raise Stop(f'--checked needs --why "what you compared", at least {SHORTEST_REASON} characters')
    files = Files(folder=True)
    _, data = load_claims(files)
    claims, rows = data.get("claim", []), ledger_rows(files.read(LEDGER))[0]
    ident = ident.replace("\\", "/")
    claim = next((c for c in claims if c["id"] == ident), None)
    if claim:
        raise Stop(f"{ident} is a claim: --checked {claim.get('row', claim['source'])} renews it with all claims on the same "
                   + ("row" if "row" in claim else "file"))
    if ident in rows:
        concerned = [c for c in claims if c.get("row") == ident]
    elif ident in DETAIL and files.read(ident) is not None:
        concerned = [{**c, "pages": {ident: c["pages"][ident]}} for c in claims if ident in c["pages"]]
    else:
        concerned = [c for c in claims if c["source"] == ident and "row" not in c]
        if not concerned:
            raise Stop(f"{ident} is no ledger row, no source file of a claim and no detail page ({', '.join(DETAIL)})")
    wrong = []
    for c in concerned:
        finding = None if ident in DETAIL else source_finding(files, c, rows)
        wrong += ([finding] if finding else []) + list(page_findings(files, c))
    if wrong:
        for file, line, what in wrong:
            print(f"{file}:{line}: {what}")
        raise Stop(f"source and pages do not agree, so {ident} is not marked as checked")
    show(files, ident, concerned, rows)
    record = {"date": str(datetime.date.today())}
    record["hash"] = row_state(*rows[ident][1:]) if ident in rows else digest(plain(files.read(ident)))
    if ident in DETAIL:
        record["lines"] = " ".join(number_hashes(files.read(ident)))
    record["why"] = why
    write_checked({**data["checked"], ident: record})
    print(f"{ident} is marked as checked. Stage {CLAIMS} with the pages.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--checked", metavar="ID", action="append")
    ap.add_argument("--why", metavar="TEXT")
    given = ap.parse_args(argv)
    if given.why is not None and not given.checked:
        ap.error("--why belongs to --checked")
    start = time.perf_counter()
    try:
        if given.checked:
            if len(given.checked) > 1:
                raise Stop("one --checked at a time")
            mark_checked(given.checked[0], given.why)
            return 0
        findings = check(Files(folder=given.all))
    except Stop as e:
        print(f"NOT DONE: {e}")
        return 1
    except Exception as e:  # a broken list or file must not pass
        print(f"NOT DONE: {type(e).__name__}: {e}")
        return 1
    for file, line, what in findings:
        print(f"{file}:{line}: {what}")
    where = "working folder" if given.all else "staged files"
    print(f"claims checked ({where}) in {time.perf_counter() - start:.1f} s:",
          f"{len(findings)} findings, so do not commit" if findings else "nothing found")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
