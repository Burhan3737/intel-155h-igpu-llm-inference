r"""Tests of check_public.py with made-up data: python tools\test_check_public.py

Whatever has to look private is put together from two parts, so that this file passes the check itself.
"""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_public as check  # noqa: E402  (found only because of the line above)

STORY = "On Monday the mayor of a small town found nine silver spoons behind the old mill. “Nobody misses them,” she said."
ARTICLES = set(check.runs(check.WORD.findall(STORY.lower())))
SECRET = [check.find("name of a person or account", "Zweistein", False), check.find("name of a person or account", "Acme", True),
          check.find("computer name", "DESK-4711", False)]


def found(text, path="research/notes.md"):
    return check.scan(path, text.encode(), check.RULES + SECRET, ARTICLES)


class Search(unittest.TestCase):
    def test_finds_keys(self):
        for text in ("AK" + "IA" + "Q7" * 8, "gh" + "p_" + "a1" * 15, "hf" + "_" + "aB3" * 10, "sk" + "-" + "a1B2" * 8,
                     "AI" + "za" + "x" * 35, "xo" + "xb-" + "1234567890ab", "ey" + "J" + "a" * 20 + "." + "b" * 20,
                     "-----BEGIN RSA " + "PRIVATE KEY-----", "ssh-ed25519 " + "AAAA" + "C3" * 20,
                     "https://me:" + "geheim99@" + "host/x", "api_key = " + "'abcdefgh1234'", '{"password"' + ': "abcdefgh1234"}'):
            with self.subTest(text[:9]):
                self.assertEqual(found("one\n" + text), {(2, "key or password")})

    def test_finds_personal_data(self):
        for text, kind in (("ask ann.lee" + "@" + "mail.org", "email address"),
                           (r"C:\Us" + r"ers\Zoe\x", "path in a user folder"),
                           (r"C:\\Us" + r"ers\\Zoe\\x", "path in a user folder"),
                           ("/c/Us" + "ers/zoe/x", "path in a user folder"),
                           ("cd /ho" + "me/zoe", "path in a user folder"),
                           ("S-1-5-" + "21-11-22-33-1001", "serial number or device ID"),
                           ("aa:bb:cc" + ":dd:ee:ff", "serial number or device ID"),
                           ("| Serial " + "number | PF4X12345 |", "serial number or device ID"),
                           ("by zweistein_2", "name of a person or account"),
                           ("Acme" + "@laptop", "name of a person or account"),
                           ('"user' + '": "acme"', "name of a person or account"),
                           ("on desk-4711", "computer name"),
                           ("It waits for the " + "user's answer", "note about a person"),
                           ("Counted by another " + "agent", "note about who did the work")):
            with self.subTest(text):
                self.assertEqual(found("one\n\n" + text), {(3, kind)})

    def test_finds_presence_and_held_out_answers(self):
        there = "log of when somebody was there"
        self.assertEqual(found('{\n "lid": "open",\n "user"' + ': "away"\n}', "results/a.json"), {(3, there)})
        self.assertEqual(found("time,lid,user\n1,open,away\n", "results/a.csv"), {(1, there)})
        self.assertEqual(found("time,user_ms\n1,2\n", "results/a.csv"), set())
        self.assertEqual(found('OPEN = {"user"' + ': "away"}', "bench/test_a.py"), set(), "made-up data in a test")
        self.assertEqual(found('{"final"' + ": true}", "results/a.json"), {(1, "held-out prompt or answer")})

    def test_finds_news_articles(self):
        answer = '{"prompt": "%s",\n "text": "A mayor found spoons.",\n "token_ids": [\n  12,\n  7]}'
        self.assertEqual(found(answer % "summary-2", "results/a.json"), {(2, "news article: answer"), (3, "news article: answer")})
        self.assertEqual(found(answer % "summary", "results/a.json"), set())
        copied = "news article: copied passage"
        self.assertEqual(found("First.\nIt says: The mayor of a small TOWN, found nine\nsilver spoons."), {(2, copied)})
        self.assertEqual(found(r'{"a": "The old mill.\n\u201cNobody misses them,\u201d she said."}', "results/a.json"), {(1, copied)})
        self.assertEqual(found("The mayor of a small town found ten silver spoons."), set(), "only 7 words in a row")

    def test_keeps_lines_and_long_numbers_in_records(self):
        self.assertEqual(found('{"a": 1,\n "b": -2.5,\n "c": 7, "seri' + 'al": 1234567}', "results/a.json"), {(3, "serial number or device ID")})

    def test_leaves_harmless_lines_alone(self):
        for text in ("SHA-256 03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8", r"C:\Users\Jane Doe\x",
                     r"C:\Users\<name>\x", r"<home>\.cache", "https://huggingface.co/users/x1", "An Acme laptop", "hf_hub_download",
                     "risk-free-and-otherwise-quite-long", "a = q@k.T", "@contextlib.contextmanager", "git@github.com:x/y.git", "desk@my.library.example",
                     "2026-12-24T14:47:24.123", "DESK-47110", "Serial number: not recorded", "http://127.0.0.1:18080/x", "user = 5",
                     "a benchmark for coding agents"):
            with self.subTest(text):
                self.assertEqual(found(text), set())

    def test_judges_files_as_a_whole(self):
        for data, kind in ((b"\x00\x01", "binary file, or not UTF-8"), (b"\xff\xfe", "binary file, or not UTF-8"), (None, "larger than 5 MB")):
            self.assertEqual(check.scan("research/a.txt", data, check.RULES, ARTICLES), {(0, kind)})
        foreign = "model, engine or foreign source"
        for path, kind in (("CONTEXT.md", "not in a public folder"), (".vscode/x", "not in a public folder"), ("models/a.txt", foreign),
                           ("engines/src/other/x.cpp", foreign), ("bench/prompts/held-out/code.txt", "held-out prompt or answer"),
                           ("bench/prompts/summary-3.txt", "news article"), ("research/prompt-sources/x/q.jsonl", "news article"),
                           ("tools/.env", "key or password"), ("bench/.work/x", "temporary file"),
                           ("results/raw/x.running", "temporary file")):
            with self.subTest(path):
                self.assertEqual(found("", path), {(0, kind)})
        for path in ("README.md", "THIRD-PARTY.md", ".gitignore", "engines/VERSIONS.md", "engines/patches/0001-x.patch", "models/MANIFEST.md",
                     "engines/src/ram-read/ram-read.cpp", "research/prompt-sources/x/LICENSE", "bench-next/prompts/summary.txt"):
            with self.subTest(path):
                self.assertEqual(found("", path), set())


class Run(unittest.TestCase):
    """The whole check, with made-up files instead of git's."""

    def setUp(self):
        self.folder = Path(__file__).resolve().parent / ".work"
        shutil.rmtree(self.folder, ignore_errors=True)  # left behind if an earlier test run was cut off
        self.folder.mkdir()
        self.addCleanup(shutil.rmtree, self.folder)

    def run_check(self, files, **options):
        out = io.StringIO()
        fakes = dict(staged=lambda everything: [(path, "100644", "id " + path) for path in files],
                     read=lambda blobs: {"id " + path: text.encode() for path, text in files.items()},
                     private=lambda: SECRET, news_articles=lambda: ARTICLES, ROOT=self.folder, ACCEPTED=self.folder / "ok.txt")
        with mock.patch.multiple(check, **fakes), contextlib.redirect_stdout(out):
            return check.main(SimpleNamespace(**{"all": False, "accept": None, "why": None, **options})), out.getvalue()

    def test_shows_only_file_line_and_kind(self):
        code, out = self.run_check({"research/Zweistein.md": "one\nZweistein was here\n"})
        self.assertEqual(code, 1)
        self.assertNotIn("zweistein", out.lower())
        self.assertIn("research/***.md: name of a person or account\nresearch/***.md:2: name of a person or account\n", out)

    def test_clean_files_pass(self):
        self.assertEqual(self.run_check({"research/a.md": "one\n", "tools/b.py": ""})[0], 0)

    def test_accepts_a_line_until_it_changes(self):
        files = {"research/a.md": "one\nWhat the " + "user sees\n"}
        self.assertEqual(self.run_check(files)[0], 1)
        self.assertEqual(self.run_check(files, accept=r"research\a.md:2", why="means any reader")[0], 0)
        self.assertEqual(self.run_check(files)[0], 0)
        self.assertEqual(self.run_check({"research/a.md": "\n\none\nWhat the " + "user sees\n"})[0], 0, "moved, but the same")
        self.assertEqual(self.run_check({"research/a.md": "one\nWhat the " + "user saw\n"})[0], 1)

    def test_accepts_no_keys_and_no_empty_places(self):
        for text in ("hf" + "_" + "aB3" * 10, "one"):
            with self.assertRaises(check.NotChecked):
                self.run_check({"research/a.md": text}, accept="research/a.md:1", why="because")

    def test_refuses_during_a_benchmark(self):
        (self.folder / "results/raw").mkdir(parents=True)
        (self.folder / "results/raw/x.running").touch()
        lock = self.folder / "engines/IN-USE.txt"
        lock.parent.mkdir()
        for text in (f"a run, pid {os.getpid()}. In use", "by somebody who left no pid"):
            lock.write_text(text, "utf-8")
            with self.subTest(text), self.assertRaises(check.NotChecked):
                self.run_check({"research/a.md": "one"})

    def test_a_run_that_was_cut_off_stops_no_commit(self):
        (self.folder / "results/raw").mkdir(parents=True)
        (self.folder / "results/raw/x.running").touch()
        self.assertEqual(self.run_check({"research/a.md": "one"})[0], 0, "no lock")
        ended = subprocess.Popen([sys.executable, "-c", ""])
        ended.wait()
        (self.folder / "engines").mkdir()
        (self.folder / "engines/IN-USE.txt").write_text(f"a run, pid {ended.pid}. In use", "utf-8")
        del ended
        self.assertEqual(self.run_check({"research/a.md": "one"})[0], 0, "its program has ended")


class System(unittest.TestCase):
    def test_understands_git(self):
        replies = {"diff": b":000000 100644 000 aaa A\x00a b.md\x00:100644 100755 111 bbb M\x00c.py\x00",
                   "ls-files": b"100644 aaa 0\ta b.md\x00100644 ccc 0\td.md\x00"}
        with mock.patch.object(check, "git", lambda *args, data=None: replies[args[0]]):
            self.assertEqual(check.staged(), [("a b.md", "100644", "aaa"), ("c.py", "100755", "bbb")])
            self.assertEqual(check.staged(True), [("a b.md", "100644", "aaa"), ("d.md", "100644", "ccc")])

        def git(*args, data=None):
            if args[1] == "--batch-check":
                return b"aaa blob 5\nbbb blob 0\nccc blob 5000001\n"
            self.assertEqual(data, b"aaa\nbbb\n", "the large file is never read")
            return b"aaa blob 5\nx\ny\nz\nbbb blob 0\n\n"
        with mock.patch.object(check, "git", git):
            self.assertEqual(check.read({"aaa", "bbb", "ccc"}), {"aaa": b"x\ny\nz", "bbb": b"", "ccc": None})

    def test_reads_serial_numbers(self):
        self.assertGreater(len(check.serials()), 2)


if __name__ == "__main__":
    unittest.main()
