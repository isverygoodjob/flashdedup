"""End-to-end tests for the command-line interface."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from flashdedup.cli import build_parser, main

SAMPLE_LINES = [
    {"title": "央行今日开展七天期逆回购操作，维护流动性合理充裕",
     "time": "2026-12-12T09:20:00+08:00", "source": "Example Wire"},
    {"title": "央行今日开展七天期逆回购操作 维护流动性合理充裕！",
     "time": "2026-12-12T09:21:00+08:00", "source": "Example Wire (repost)"},
    {"title": "Nvidia unveils next generation AI chip as shares rise in premarket trading",
     "time": "2026-12-12T13:30:00Z", "source": "Example Wire"},
    {"title": "港股恒生指数收盘上涨，科技股领涨大市",
     "time": "2026-12-12T16:10:00+08:00", "source": "Example Wire"},
]


def write_jsonl(path, items):
    path.write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items),
        encoding="utf-8",
    )


class CliTests(unittest.TestCase):
    def run_cli(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_end_to_end_on_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "in.jsonl"
            output_path = Path(tmp) / "out.jsonl"
            write_jsonl(input_path, SAMPLE_LINES)

            code, stdout, stderr = self.run_cli(
                ["--stats", str(input_path), "-o", str(output_path)]
            )

            self.assertEqual(code, 0)
            self.assertEqual(stdout, "")
            self.assertIn("4 in, 3 kept, 1 duplicates dropped", stderr)
            kept = [
                json.loads(line)
                for line in output_path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(len(kept), 3)
            # UTC input is converted to Asia/Shanghai by default.
            nvidia = next(i for i in kept if i["title"].startswith("Nvidia"))
            self.assertEqual(nvidia["time_local"], "2026-12-12T21:30:00+08:00")
            # Original fields pass through untouched.
            self.assertEqual(nvidia["time"], "2026-12-12T13:30:00Z")

    def test_stdout_output_and_keyword_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "in.jsonl"
            write_jsonl(input_path, SAMPLE_LINES)
            code, stdout, _ = self.run_cli(
                ["--include", "nvidia,恒生指数", str(input_path)]
            )
            self.assertEqual(code, 0)
            kept = [json.loads(line) for line in stdout.splitlines()]
            self.assertEqual(len(kept), 2)
            self.assertTrue(kept[0]["title"].startswith("Nvidia"))
            self.assertEqual(kept[1]["title"], "港股恒生指数收盘上涨，科技股领涨大市")

    def test_no_time_conversion(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "in.jsonl"
            write_jsonl(input_path, SAMPLE_LINES[:1])
            code, stdout, _ = self.run_cli(["--no-time-conversion", str(input_path)])
            self.assertEqual(code, 0)
            self.assertNotIn("time_local", json.loads(stdout))

    def test_invalid_json_reports_line_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "bad.jsonl"
            input_path.write_text('{"title": "ok"}\nnot json\n', encoding="utf-8")
            code, _, stderr = self.run_cli([str(input_path)])
            self.assertEqual(code, 2)
            self.assertIn(":2:", stderr)

    def test_missing_input_file(self):
        code, _, stderr = self.run_cli(["/nonexistent/flashdedup-nope.jsonl"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read input", stderr)

    def test_help_mentions_main_flags(self):
        help_text = build_parser().format_help()
        for flag in ("--threshold", "--include", "--exclude", "--timezone", "--stats"):
            self.assertIn(flag, help_text)

    def test_invalid_threshold_rejected(self):
        with self.assertRaises(SystemExit):
            build_parser().parse_args(["--threshold", "1.5"])


if __name__ == "__main__":
    unittest.main()
