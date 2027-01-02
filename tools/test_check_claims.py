r"""Tests of check_claims.py: python tools\test_check_claims.py

Each test works on a copy of the project in tools/.work: first a small made-up one, at the end the real pages and sources.
"""
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_claims as check  # noqa: E402  (found only because of the line above)

REAL = Path(__file__).resolve().parent.parent
WORK = Path(__file__).resolve().parent / ".work"
HEAD = "| ID | Row | Hypothesis | Prediction | Result | Verdict | Conditions | Reason | Evidence |\n|---|---|---|---|---|---|---|---|---|\n"


def row(ident, result, verdict="Helped"):
    return f"| {ident} | 1 | h | p | {result} | {verdict} | c | r | e |\n"


MADE_UP = {
    "experiments/LEDGER.md": HEAD + row("E001", "2.39x over three rounds") + row("E002", "No result yet", "*Planned*")
                             + row("E003", "a count, 1.5 tokens"),
    "results/a/evaluation.md": "# A\n\nThe figure is **3.11x** here, on 20 prompts.\n\nAnother paragraph.\n",
    "README.md": "# Fast: 3.11x\n\n1. Build b13683, E001 with Qwen3.5-9B.\n2. It is 3.11x as fast, and DFlash 2.39x.\n"
                 "3. [More](results/README.md#the-final-check) with 32 GB.\n",
    "results/README.md": "# All\n\n## The final check\n\nThe result is 3.11x. See [log](../experiments/LEDGER.md).\n",
    "engines/patches/README.md": "# Patches\n\nE003 is a count of 1.5 tokens.\n\n| Helper | Gain |\n|---|---|\n| DFlash | 7% |\n| DFlux | 9% |\n",
    "experiments/NEGATIVE_RESULTS.md": "# Not\n\n[up](#not)\n",
    "experiments/PROGRESS.md": "# Days\n\n[results](../results/README.md)\n",
    "tools/claims.toml": """
[[claim]]
id = "final"
source = "results/a/evaluation.md"
says = "**3.11x** here"
[claim.pages]
"README.md" = ["Fast: 3.11x", "It is 3.11x"]
"results/README.md" = ["The result is 3.11x"]

[[claim]]
id = "dflash"
source = "experiments/LEDGER.md"
row = "E001"
says = "2.39x over three rounds"
[claim.pages]
"README.md" = ["DFlash 2.39x"]

[[exception]]
text = "32 GB"
why = "size"
""",
}


def remove(folder):
    """Also git's read-only files, which shutil.rmtree alone leaves behind on Windows."""
    for path in folder.rglob("*"):
        if path.is_file():
            path.chmod(0o600)
    shutil.rmtree(folder, ignore_errors=True)


class Case(unittest.TestCase):
    def setUp(self):
        remove(WORK)  # left behind if an earlier test run was cut off
        WORK.mkdir()
        self.addCleanup(remove, WORK)
        patch = mock.patch.object(check, "ROOT", WORK)
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, path, text):
        (WORK / path).parent.mkdir(parents=True, exist_ok=True)
        (WORK / path).write_bytes(text.encode())

    def edit(self, path, old, new):
        text = (WORK / path).read_bytes().decode()
        self.assertIn(old, text, "the test itself is out of date")
        self.write(path, text.replace(old, new, 1))

    def run_check(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check.main(list(args or ["--all"]))
        return code, out.getvalue()

    def assert_fails(self, *parts, args=()):
        code, out = self.run_check(*args)
        self.assertEqual(code, 1, out)
        for part in parts:
            self.assertIn(part, out)
        return out

    def assert_passes(self, *args):
        code, out = self.run_check(*args)
        self.assertEqual(code, 0, out)

    def mark(self, ident):
        self.assertEqual(self.run_check("--checked", ident, "--why", "read source and page")[0], 0)


class MadeUp(Case):
    def setUp(self):
        super().setUp()
        for path, text in MADE_UP.items():
            self.write(path, text)
        for ident in ("results/a/evaluation.md", "E001", "E003", "results/README.md", "engines/patches/README.md", "experiments/NEGATIVE_RESULTS.md"):
            self.mark(ident)

    def add(self, text):
        listing = (WORK / "tools/claims.toml").read_text("utf-8")
        at = listing.index(check.WRITTEN)
        self.write("tools/claims.toml", listing[:at] + text + "\n" + listing[at:])

    def test_passes(self):
        self.assert_passes()

    def test_source_lost_its_text(self):  # a
        self.edit("results/a/evaluation.md", "**3.11x**", "**3.05x**")
        self.assert_fails("results/a/evaluation.md:", "no longer says")

    def test_ledger_row_lost_its_text(self):  # a
        self.edit("experiments/LEDGER.md", "2.39x over", "2.31x over")
        self.assert_fails("experiments/LEDGER.md:3:", "E001 no longer says")

    def test_changed_figure_on_a_detail_page(self):  # b
        self.edit("results/README.md", "3.11x", "3.29x")
        self.assert_fails("results/README.md:5:", 'Here stands "The result is 3.29x"')

    def test_changed_figure_in_the_readme(self):  # b and c
        self.edit("README.md", "DFlash 2.39x", "DFlash 2.93x")
        self.assert_fails("README.md:4:", "[dflash]", "covers 2.93")

    def test_figure_without_a_claim_on_a_detail_page(self):
        self.edit("engines/patches/README.md", "| DFlux | 9% |", "| DFlux | 8% |")
        out = self.assert_fails("this page has changed", "changed line with figures that no claim covers: | DFlux | 8% |")
        self.assertNotIn("DFlash", out)
        self.mark("engines/patches/README.md")
        self.assert_passes()

    def test_swapped_labels_on_a_detail_page(self):
        self.edit("engines/patches/README.md", "| DFlash | 7% |\n| DFlux |", "| DFlux | 7% |\n| DFlash |")
        self.assert_fails("engines/patches/README.md:")

    def test_spaces_wrapping_padding_and_bold_are_no_change(self):
        self.edit("results/README.md", "The result is 3.11x. See", "The   result is\n**3.11x**. See")
        self.edit("engines/patches/README.md", "|---|---|\n| DFlash | 7% |", "| ------ | ------ |\n|   DFlash   |   **7%**   |")
        self.edit("README.md", "It is 3.11x as fast", "It is\n   **3.11x** as fast")
        self.edit("results/a/evaluation.md", "The figure is **3.11x** here, on", "The figure is 3.11x\nhere,  on")
        self.assert_passes()

    def test_a_correct_figure_may_appear_again(self):
        self.edit("README.md", "with 32", "It is 3.11x; DFlash 2.39x; with 32")
        self.assert_passes()
        self.edit("README.md", "It is 3.11x;", "It is 3.12x;")
        self.assert_fails("covers 3.12")

    def test_new_figure_in_the_readme(self):  # c
        self.edit("README.md", "with 32 GB.", "with 32 GB. Now 7% better.")
        self.assert_fails("README.md:5: no claim and no exception covers 7")

    def test_exception_has_a_fixed_number(self):  # c
        self.edit("README.md", "32 GB.", "32 GB. It reads 32 GB per second.")
        self.assert_fails('the exception "32 GB" stands 2 times')
        self.add('[[exception]]\ntext = "per second"\ntimes = 2\nwhy = "a test"')
        self.assert_fails('"per second" stands 1 times')

    def test_source_changed_anywhere(self):  # d
        self.edit("results/a/evaluation.md", "Another paragraph", "A new one")
        self.assert_fails("results/a/evaluation.md:", "[final] this file has changed", "--checked results/a/evaluation.md")
        self.mark("results/a/evaluation.md")
        self.assert_passes()
        self.assertIn('why = "read source and page"', (WORK / "tools/claims.toml").read_text("utf-8"))

    def test_one_command_renews_all_claims_of_a_file(self):
        self.add('[[claim]]\nid = "second"\nsource = "results/a/evaluation.md"\nsays = "Another"\n[claim.pages]\n"README.md" = ["32 GB"]')
        self.edit("results/a/evaluation.md", "Another paragraph", "Another paragraf")
        out = self.assert_fails("[final, second] this file has changed")
        self.assertEqual(out.count("this file has changed"), 1)
        self.mark("results/a/evaluation.md")
        self.assert_passes()

    def test_checked_shows_what_it_accepts(self):
        def git(*args):
            subprocess.run(["git", "-C", str(WORK), *args], check=True, capture_output=True)
        with mock.patch.dict(os.environ):
            for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
                os.environ.pop(name, None)
            self.assertIn("not in HEAD yet", self.run_check("--checked", "E001", "--why", "read source and page")[1])
            git("init", "-q")
            git("add", ".")
            git("commit", "-qm", "made up")
            self.edit("results/a/evaluation.md", "on 20 prompts", "on 2 prompts")
            self.edit("experiments/LEDGER.md", "over three rounds", "over three rounds, 7 W")
            self.edit("results/README.md", "# All", "# All results, E001")
            for ident, parts in (
                    ("results/a/evaluation.md", ("-The figure is **3.11x** here, on 20 prompts.", "+The figure is **3.11x** here, on 2 prompts.",
                                                 "README.md:4: 2. It is 3.11x as fast", "results/README.md:5: The result is 3.11x.")),
                    ("E001", ("- result: 2.39x over three rounds", "+ result: 2.39x over three rounds, 7 W",
                              "README.md:4: 2. It is 3.11x as fast", "results/README.md:1: # All results, E001")),
                    ("results/README.md", ("-# All", "+# All results, E001"))):
                code, out = self.run_check("--checked", ident, "--why", "read source and page")
                self.assertEqual(code, 0, out)
                for part in parts:
                    self.assertIn(part, out)
                self.assertLess(out.index(parts[0]), out.index("is marked as checked"))

    def test_deleted_claims_leave_their_entry(self):
        listing = (WORK / "tools/claims.toml").read_text("utf-8")
        start, end = listing.index("[[claim]]"), listing.index('[[claim]]\nid = "dflash"')
        self.write("tools/claims.toml", listing[:start] + listing[end:])
        self.assert_fails("tools/claims.toml:", "[checked] holds results/a/evaluation.md, which no claim")

    def test_every_finished_row_has_a_fingerprint(self):  # d: E003 has no claim
        self.edit("experiments/LEDGER.md", "1.5 tokens", "1.6 tokens")
        self.assert_fails("experiments/LEDGER.md:5: row E003 has changed", "engines/patches/README.md", "--checked E003")
        self.mark("E003")
        self.assert_passes()

    def test_ledger_verdict_changed(self):  # d
        self.edit("experiments/LEDGER.md", "| Helped |", "| Inconclusive |")
        self.assert_fails("row E001 has changed", "It appears on: README.md.")

    def test_checked_row_cannot_disappear(self):
        self.edit("experiments/LEDGER.md", row("E003", "a count, 1.5 tokens"), "")
        self.assert_fails("row E003 was checked before and is not there")

    def test_checked_needs_a_reason_and_agreement(self):  # d
        self.edit("results/a/evaluation.md", "on 20", "on 21")
        before = (WORK / "tools/claims.toml").read_bytes()
        for args in (["--checked", "results/a/evaluation.md"], ["--checked", "results/a/evaluation.md", "--why", "  "], ["--checked", "results/a/evaluation.md", "--why", "read it, fine."],
                     ["--checked", "nothing", "--why", "read source and page"], ["--checked", "dflash", "--why", "read source and page"],
                     ["--checked", "README.md", "--why", "read source and page"], ["--checked", "all", "--why", "read source and page"],
                     ["--checked", "final", "--why", "read source and page"],
                     ["--checked", "experiments/LEDGER.md", "--why", "read source and page"],
                     ["--checked", "results/a/evaluation.md", "--checked", "E001", "--why", "read source and page"]):
            self.assertEqual(self.run_check(*args)[0], 1, args)
        self.edit("results/README.md", "3.11x", "3.29x")
        for ident in ("results/a/evaluation.md", "results/README.md"):
            self.assertEqual(self.run_check("--checked", ident, "--why", "read source and page")[0], 1)
        self.assertEqual((WORK / "tools/claims.toml").read_bytes(), before)

    def test_new_ledger_row(self):  # e
        self.write("experiments/LEDGER.md", MADE_UP["experiments/LEDGER.md"] + row("E004", "9.9x"))
        self.assert_fails("experiments/LEDGER.md:6: E004 has a result", "row E004 has a result and was never checked")
        self.add('[[not_on_pages]]\nrows = ["E004"]\nwhy = "a test"')
        self.mark("E004")
        self.assert_passes()

    def test_unreadable_and_double_rows(self):
        for line in ("| E004 | 1 | h | p | 9x | Helped |\n", row("E004", "9x").replace("| E004", "| **E004**"),
                     row("E004", "a | b"), "|E004 " + row("E004", "9x")[6:]):
            with self.subTest(line):
                self.write("experiments/LEDGER.md", MADE_UP["experiments/LEDGER.md"] + line)
                self.assert_fails("experiments/LEDGER.md:6: this row cannot be read")
        self.write("experiments/LEDGER.md", MADE_UP["experiments/LEDGER.md"] + row("E003", "9x"))
        self.assert_fails("experiments/LEDGER.md:6: E003 is already in line 5")

    def test_which_rows_are_open(self):
        for result in ("", "Postponed", "*Postponed*", "No speed yet.", "No result yet", "**No result yet.** See E001", "Not run yet", "Open", "Running", "*Planned*"):
            self.assertTrue(check.is_open(result), result)
        for result in ("No speed yet. 1.82 tokens", "Postponed after 2 runs", "No result yet, but 4.5 tokens", "Not run", "Planned for 3 runs", "Open, 2x so far", "9x"):
            self.assertFalse(check.is_open(result), result)

    def test_list_names_no_row(self):  # e
        self.add('[[not_on_pages]]\nrows = ["E999"]\nwhy = "a test"')
        self.assert_fails("E999, which is no ledger row")

    def test_broken_link(self):  # f
        self.edit("experiments/PROGRESS.md", "results/README.md", "results/GONE.md")
        self.assert_fails("experiments/PROGRESS.md:3:", "leads to no file")

    def test_renamed_heading(self):  # f
        self.edit("results/README.md", "## The final check", "## The last check")
        self.assert_fails("README.md:5:", "names a heading")

    def test_links_in_code_and_to_the_web_are_left_alone(self):  # f
        self.edit("experiments/PROGRESS.md", "# Days", "# Days\n\n`[x](gone.md)` [y](https://example.com/x)\n\n```\n[z](gone)\n```")
        self.assert_passes()

    def test_a_broken_list_does_not_pass(self):
        self.edit("tools/claims.toml", "[[exception]]", "[[exeption]]")
        self.assert_fails("unknown table")
        self.write("tools/claims.toml", "[[claim]\n")
        self.assert_fails("cannot be read")

    def test_checks_what_is_staged(self):
        def git(*args):
            subprocess.run(["git", "-C", str(WORK), *args], check=True, capture_output=True)
        with mock.patch.dict(os.environ):
            for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
                os.environ.pop(name, None)
            git("init", "-q")
            code, out = self.run_check_staged()
            self.assertEqual(code, 1)
            self.assertIn("git add it", out)
            git("add", ".")
            self.assertEqual(self.run_check_staged()[0], 0)
            self.edit("results/README.md", "3.11x", "3.29x")
            self.assertEqual(self.run_check_staged()[0], 0, "only the folder is wrong")
            self.assert_fails("results/README.md:5:")
            git("add", ".")
            self.edit("results/README.md", "3.29x", "3.11x")
            self.assertEqual(self.run_check_staged()[0], 1, "only the staged file is wrong")
            self.assert_passes()
            git("add", ".")
            git("rm", "-q", "--cached", "experiments/LEDGER.md")
            self.assertIn("leads to no file", self.run_check_staged()[1], "the file is in the folder, but not in the commit")

    def run_check_staged(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check.main([])
        return code, out.getvalue()


def unnoticed(page):
    """Changes one figure of the page at a time and returns the changes that no finding reports, and how many were tried."""
    files = check.Files(folder=True)
    _, data = check.load_claims(files)
    claims, text = data["claim"], files.read(page)
    hidden = {i for m in check.NOT_A_FIGURE.finditer(text) for i in range(*m.span())}
    figures = [m for m in check.FIGURE.finditer(text) if m.start() not in hidden]  # names and link targets are no figures
    missed = []
    for m in figures:
        new = m[0][:-1] + str((int(m[0][-1]) + 3) % 10)
        files.cache[page] = text[:m.start()] + new + text[m.end():]
        found = (check.readme_findings(files, claims, data["exception"]) if page == check.README else
                 (f for f in check.detail_findings(files, claims, data["checked"]) if f[0] == page))
        if next(found, None) is None:
            missed.append((check.line_of(text, m.start()), m[0]))
    return missed, len(figures)


class Real(Case):
    """A copy of the real list, pages and sources, and of every file that their links name."""

    def setUp(self):
        super().setUp()
        with mock.patch.object(check, "ROOT", REAL):
            files = check.Files(folder=True)
            _, data = check.load_claims(files)
            paths = {check.CLAIMS, check.LEDGER, *check.LINKED, *(c["source"] for c in data["claim"])}
            for page in check.LINKED:
                for m in check.LINK.finditer(check.outside_code(files.read(page))):
                    target = (m[1] or m[2]).partition("#")[0]
                    if target and "://" not in target:
                        paths.add(os.path.normpath(os.path.join(os.path.dirname(page), target)).replace("\\", "/"))
        for path in paths:
            if (REAL / path).is_dir():
                (WORK / path).mkdir(parents=True, exist_ok=True)
            elif (REAL / path).is_file():
                (WORK / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(REAL / path, WORK / path)

    def planted(self, path, old, new, *parts):
        """The mistake is found, and without it all is well again."""
        with self.subTest(f"{path}: {old} -> {new}"):
            before = (WORK / path).read_bytes()
            self.edit(path, old, new)
            self.assert_fails(*parts)
            (WORK / path).write_bytes(before)

    def test_passes(self):
        self.assert_passes()

    def test_changed_source(self):
        final = "results/final-check/evaluation.md"
        self.planted(final, "**The official figure is 3.11x**", "**The official figure is 3.01x**", f"{final}:", "[final-official]")
        self.planted(final, "| Default runs within 20% | 90% |", "| Default runs within 20% | 80% |", "this file has changed")
        for path, old, new in (("experiments/LEDGER.md", "DFlux 2.20x (10.91 tok/s", "DFlux 2.20x (10.19 tok/s"),
                               ("results/official-session.md", "| 5.39 | 21.07", "| 5.39 | 21.70"),
                               ("experiments/LEDGER.md", "`server-igpu-mtp45k-n3` got **0 wrong;**", "`server-igpu-mtp45k-n3` got **1 wrong;**"),
                               ("experiments/LEDGER.md", "instead of 33.7", "instead of 31.7"),
                               ("research/word-table.md", "about 6% each", "about 3% each"),
                               ("research/field-map.md", "9.1 GB with DFlash", "9.9 GB with DFlash")):
            self.planted(path, old, new, "no longer")

    def test_changed_rows(self):
        text = (WORK / "experiments/LEDGER.md").read_bytes().decode()
        for ident in ("E122", "E087", "E088", "E071", "E147"):
            line = next(l for l in text.split("\n") if l.startswith(f"| {ident} |"))
            cells = re.split(r"(?<!\\)\|", line)
            cells[5] = " 99.9 ms "
            self.planted("experiments/LEDGER.md", line, "|".join(cells), f"row {ident}", f"--checked {ident}")

    def test_swapped_labels(self):
        for page, old, new in (("README.md", "A helper model, DFlux.", "A helper model, DFlash."),
                               ("README.md", "| DFlash in Intel's OpenVINO", "| MTP in Intel's OpenVINO"),
                               ("README.md", "| Code | 4.37x |", "| School maths | 4.37x |"),
                               ("results/README.md", "| With the helper MTP |", "| With the helper DFlash |"),
                               ("results/README.md", "| School maths | 5.40 |", "| Code | 5.40 |"),
                               ("results/README.md", "| Round | Default | With the helper DFlux and my changes |",
                                "| Round | With the helper DFlux and my changes | Default |")):
            self.planted(page, old, new, f"{page}:", "is not on the page")

    def test_changed_figure_on_one_detail_page(self):
        for page, old, new in (("results/README.md", "(11.94-13.55)** | **2.39x**", "(11.94-13.55)** | **2.93x**"),
                               ("engines/patches/README.md", "234.4 instead of 265.3", "243.4 instead of 265.3"),
                               ("experiments/NEGATIVE_RESULTS.md", "against 2.39x with", "against 2.93x with")):
            self.planted(page, old, new, f"{page}:", new.split()[0].strip("|"))

    def test_rows_and_renamed_heading(self):
        text = (WORK / "experiments/LEDGER.md").read_bytes().decode()
        at = text.index("\n", text.index("\n| E155 |") + 1) + 1
        self.write("experiments/LEDGER.md", text[:at] + row("E156", "4.2x") + text[at:])
        self.assert_fails("E156 has a result")
        self.write("experiments/LEDGER.md", text)
        self.planted("results/README.md", "## Are the answers still as good?", "## Are the answers as good?", "names a heading")
        self.planted("README.md", "## Why the laptop is slow", "## Why the laptop is slow\n\nNow 21.4 tok/s.", "covers 21.4")

    def test_every_figure_of_every_page(self):
        with mock.patch.object(check, "ROOT", REAL), ProcessPoolExecutor(len(check.PAGES)) as pool:
            for page, (missed, tried) in zip(check.PAGES, pool.map(unnoticed, check.PAGES)):
                with self.subTest(page):
                    print(f"\n{page}: {tried - len(missed)} of {tried} changed figures found", end="", flush=True)
                    self.assertGreater(tried, 100)
                    self.assertEqual(missed, [])


if __name__ == "__main__":
    unittest.main()
