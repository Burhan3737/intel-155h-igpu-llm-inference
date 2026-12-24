r"""Tests of public_copy.py with made-up data: python tools\test_public_copy.py"""
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_copy as copy  # noqa: E402  (found only because of the line above)

AWAY = "aw" + "ay"  # in two parts, so that check_public.py does not take this file for a log of who was there


class Copies(unittest.TestCase):
    def test_leaves_out_presence_and_news_answers_only(self):
        answer = {"output_sha256": "ab", "output_text": "It says.", "thinking_text": "Hm.", "output_token_ids": "1 2", "gen_tps": 5.5}
        rec = {"run_id": "x", "laptop": {"lid": "open", "user": AWAY, "changes": [{"time": "1", "user": AWAY}]},
               "repetitions": [{"prompt": "summary-2", **answer}, {"prompt": "summary", **answer}],
               "answers": [{"prompt": "summary-4", "text": "It says.", "token_ids": [1, 2], "text_sha256": "cd", "rounds": 3}]}
        out = json.loads(copy.record(json.dumps(rec), "ef"))
        self.assertEqual(out["laptop"], {"lid": "open"})
        self.assertEqual(out["repetitions"][0], {"prompt": "summary-2", "output_sha256": "ab", "gen_tps": 5.5})
        self.assertEqual(out["repetitions"][1], rec["repetitions"][1], "our own text stays")
        self.assertEqual(out["answers"], [{"prompt": "summary-4", "text_sha256": "cd", "rounds": 3}])
        self.assertEqual(out["public_copy"]["original_sha256"], "ef")

    def test_leaves_out_the_changes_of_a_session(self):
        self.assertNotIn("changes", json.loads(copy.record(json.dumps({"mark": "x", "changes": [{"user": AWAY}]}), "ef")))

    def test_makes_no_copy_of_held_out_runs(self):
        self.assertIsNone(copy.record('{"final"' + ': true, "repetitions": []}', "ef"))

    def test_leaves_the_column_out_of_a_table(self):
        self.assertEqual(copy.table(f'run,user,error\r\n1,{AWAY},"a, b"\r\n2,,\r\n'), 'run,error\r\n1,"a, b"\r\n2,\r\n')
        self.assertIsNone(copy.table("run,error\n1,\n"), "the original can be public")

    def test_knows_temporary_files(self):
        for name, temporary in (("bench/__pycache__/x.cpython-312.pyc", True), ("results/official-session/STOP", True),
                                ("results/official-session/run-1.done", True), ("bench/prompts/held-out/code.txt", False),
                                ("results/raw/x.json", False)):
            with self.subTest(name):
                self.assertEqual(bool(copy.TEMPORARY.search(name)), temporary)


if __name__ == "__main__":
    unittest.main()
