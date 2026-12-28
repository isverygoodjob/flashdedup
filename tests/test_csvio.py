"""Tests for CSV input/output (flashdedup.csvio and the CLI flags)."""

import csv
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from flashdedup import dump_csv, parse_csv
from flashdedup.cli import main

SAMPLE_CSV = (
    "title,time,source\n"
    "央行今日开展七天期逆回购操作，维护流动性合理充裕,2026-12-12T09:20:00+08:00,Example Wire\n"
    "央行今日开展七天期逆回购操作 维护流动性合理充裕！,2026-12-12T09:21:00+08:00,Example Wire (repost)\n"
    '"Nvidia unveils chip, shares rise",2026-12-12T13:30:00Z,Example Wire\n'
)


class ParseCsvTests(unittest.TestCase):
    def test_parses_rows_with_quoted_commas(self):
        items = parse_csv(SAMPLE_CSV)
        self.assertEqual(len(items), 3)
        self.assertEqual(items[2]["title"], "Nvidia unveils chip, shares rise")
        self.assertEqual(items[0]["source"], "Example Wire")

    def test_bom_and_blank_lines_tolerated(self):
        items = parse_csv("\ufefftitle,source\n\n港股收盘上涨,Example Wire\n")
        self.assertEqual(items, [{"title": "港股收盘上涨", "source": "Example Wire"}])

    def test_missing_trailing_fields_become_empty_strings(self):
        items = parse_csv("title,time,source\n只有标题\n")
        self.assertEqual(items, [{"title": "只有标题", "time": "", "source": ""}])

    def test_header_only_is_empty_list(self):
        self.assertEqual(parse_csv("title,time\n"), [])

    def test_empty_input_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv("")

    def test_duplicate_header_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv("title,title\na,b\n")

    def test_extra_fields_report_line_number(self):
        with self.assertRaises(ValueError) as ctx:
            parse_csv("title,source\nok,wire\ntoo,many,fields\n")
        self.assertIn("line 3", str(ctx.exception))


class DumpCsvTests(unittest.TestCase):
    def test_union_of_keys_in_first_seen_order(self):
        text = dump_csv([
            {"title": "甲", "time": "2026-12-12T09:20:00+08:00"},
            {"title": "乙", "time_local": "2026-12-12T09:20:00+08:00"},
        ])
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(list(rows[0]), ["title", "time", "time_local"])
        self.assertEqual(rows[0]["time_local"], "")
        self.assertEqual(rows[1]["time"], "")

    def test_none_and_nested_values(self):
        text = dump_csv([{"title": "甲", "url": None, "tags": ["芯片", "港股"]}])
        row = next(csv.DictReader(io.StringIO(text)))
        self.assertEqual(row["url"], "")
        self.assertEqual(row["tags"], '["芯片", "港股"]')

    def test_empty_items_is_empty_string(self):
        self.assertEqual(dump_csv([]), "")

    def test_round_trip(self):
        items = parse_csv(SAMPLE_CSV)
        self.assertEqual(parse_csv(dump_csv(items)), items)


class CliCsvTests(unittest.TestCase):
    def run_cli(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_csv_in_csv_out_by_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "in.csv"
            output_path = Path(tmp) / "out.csv"
            input_path.write_text(SAMPLE_CSV, encoding="utf-8")
            code, _, stderr = self.run_cli(
                ["--stats", str(input_path), "-o", str(output_path)]
            )
            self.assertEqual(code, 0)
            self.assertIn("3 in, 2 kept, 1 duplicates dropped", stderr)
            rows = list(csv.DictReader(io.StringIO(
                output_path.read_text(encoding="utf-8"))))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]["time_local"], "2026-12-12T21:30:00+08:00")

    def test_forced_formats_on_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "in.txt"
            input_path.write_text(SAMPLE_CSV, encoding="utf-8")
            code, stdout, _ = self.run_cli(
                ["--input-format", "csv", "--output-format", "csv",
                 str(input_path)]
            )
            self.assertEqual(code, 0)
            rows = list(csv.DictReader(io.StringIO(stdout)))
            self.assertEqual(len(rows), 2)

    def test_malformed_csv_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "bad.csv"
            input_path.write_text("title,source\ntoo,many,fields\n",
                                  encoding="utf-8")
            code, _, stderr = self.run_cli([str(input_path)])
            self.assertEqual(code, 2)
            self.assertIn("line 2", stderr)


if __name__ == "__main__":
    unittest.main()
