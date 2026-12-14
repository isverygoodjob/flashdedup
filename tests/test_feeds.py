"""Tests for RSS/Atom feed parsing and the CLI feed input path."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from flashdedup import deduplicate, parse_feed
from flashdedup.cli import main
from flashdedup.timeutil import convert_timestamp, parse_timestamp

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example Wire</title>
    <link>https://example.com/</link>
    <item>
      <title>央行今日开展七天期逆回购操作，维护流动性合理充裕</title>
      <description>&lt;p&gt;央行公告 &amp;amp; 说明&lt;/p&gt;</description>
      <link>https://example.com/flash/1</link>
      <guid>flash-1</guid>
      <pubDate>Sat, 12 Dec 2026 09:20:00 +0800</pubDate>
    </item>
    <item>
      <title>央行今日开展七天期逆回购操作 维护流动性合理充裕！</title>
      <link>https://example.com/flash/2</link>
      <pubDate>Sat, 12 Dec 2026 01:21:00 GMT</pubDate>
    </item>
    <item>
      <title>港股恒生指数收盘上涨，科技股领涨大市</title>
      <link>https://example.com/flash/3</link>
    </item>
  </channel>
</rss>
"""

ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Example Atom</title>
  <entry>
    <title>Nvidia unveils next generation AI chip</title>
    <summary>Shares rise in premarket trading</summary>
    <link rel="self" href="https://example.com/feed.atom"/>
    <link rel="alternate" href="https://example.com/flash/4"/>
    <id>urn:flash:4</id>
    <published>2026-12-12T13:30:00Z</published>
    <updated>2026-12-12T13:31:00Z</updated>
  </entry>
  <entry>
    <title>Oil prices fall after inventory report</title>
    <content type="html">&lt;p&gt;Larger than expected build&lt;/p&gt;</content>
    <link href="https://example.com/flash/5"/>
    <updated>2026-12-12T15:00:00Z</updated>
  </entry>
</feed>
"""


class ParseRssTests(unittest.TestCase):
    def test_rss_items(self):
        items = parse_feed(RSS)
        self.assertEqual(len(items), 3)
        first = items[0]
        self.assertEqual(first["source"], "Example Wire")
        self.assertEqual(first["url"], "https://example.com/flash/1")
        self.assertEqual(first["id"], "flash-1")
        self.assertEqual(first["time"], "Sat, 12 Dec 2026 09:20:00 +0800")
        # HTML markup and entities in the description are stripped.
        self.assertEqual(first["text"], "央行公告 & 说明")

    def test_rss_missing_fields_are_omitted(self):
        third = parse_feed(RSS)[2]
        self.assertNotIn("time", third)
        self.assertNotIn("text", third)
        self.assertNotIn("id", third)

    def test_rss_items_deduplicate(self):
        kept = deduplicate(parse_feed(RSS))
        self.assertEqual(
            [item["url"] for item in kept],
            ["https://example.com/flash/1", "https://example.com/flash/3"],
        )

    def test_rss_without_channel_raises(self):
        with self.assertRaises(ValueError):
            parse_feed('<rss version="2.0"></rss>')


class ParseAtomTests(unittest.TestCase):
    def test_atom_items(self):
        items = parse_feed(ATOM)
        self.assertEqual(len(items), 2)
        first = items[0]
        self.assertEqual(first["source"], "Example Atom")
        # The alternate link wins over rel="self".
        self.assertEqual(first["url"], "https://example.com/flash/4")
        self.assertEqual(first["id"], "urn:flash:4")
        self.assertEqual(first["time"], "2026-12-12T13:30:00Z")
        self.assertEqual(first["text"], "Shares rise in premarket trading")

    def test_atom_updated_and_content_fallbacks(self):
        second = parse_feed(ATOM)[1]
        self.assertEqual(second["time"], "2026-12-12T15:00:00Z")
        self.assertEqual(second["text"], "Larger than expected build")


class ParseFeedErrorTests(unittest.TestCase):
    def test_malformed_xml_raises(self):
        with self.assertRaises(ValueError):
            parse_feed("<rss><channel>")

    def test_unsupported_root_raises(self):
        with self.assertRaises(ValueError):
            parse_feed("<html><body>not a feed</body></html>")

    def test_bytes_input(self):
        self.assertEqual(len(parse_feed(RSS.encode("utf-8"))), 3)


class Rfc822TimestampTests(unittest.TestCase):
    def test_rss_pubdate_with_offset(self):
        self.assertEqual(
            convert_timestamp("Sat, 12 Dec 2026 09:20:00 +0800"),
            "2026-12-12T09:20:00+08:00",
        )

    def test_rss_pubdate_gmt_converts_to_shanghai(self):
        self.assertEqual(
            convert_timestamp("Sat, 12 Dec 2026 01:21:00 GMT"),
            "2026-12-12T09:21:00+08:00",
        )

    def test_garbage_still_returns_none(self):
        self.assertIsNone(parse_timestamp("not a date at all"))


class CliFeedTests(unittest.TestCase):
    def _run_cli(self, argv, stdin_text=""):
        stdout, stderr = io.StringIO(), io.StringIO()
        old_stdin = io.StringIO(stdin_text)
        import sys

        original = sys.stdin
        sys.stdin = old_stdin
        try:
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(argv)
        finally:
            sys.stdin = original
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_auto_detects_rss_on_stdin(self):
        code, out, err = self._run_cli(["--stats"], RSS)
        self.assertEqual(code, 0)
        lines = [json.loads(line) for line in out.splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["time_local"], "2026-12-12T09:20:00+08:00")
        self.assertIn("3 in, 2 kept, 1 duplicates dropped", err)

    def test_cli_explicit_atom_format(self):
        code, out, _ = self._run_cli(["--input-format", "atom"], ATOM)
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 2)

    def test_cli_bad_feed_exits_2(self):
        code, _, err = self._run_cli(["--input-format", "rss"], "<rss>")
        self.assertEqual(code, 2)
        self.assertIn("invalid feed XML", err)

    def test_sample_rss_file(self):
        sample = Path(__file__).resolve().parent.parent / "examples" / "sample.rss"
        code, out, err = self._run_cli(["--stats", str(sample)])
        self.assertEqual(code, 0)
        self.assertIn("4 in, 3 kept, 1 duplicates dropped", err)
        self.assertEqual(len(out.splitlines()), 3)


if __name__ == "__main__":
    unittest.main()
