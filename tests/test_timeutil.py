"""Tests for timestamp parsing and timezone conversion."""

import unittest
from datetime import datetime, timezone

from flashdedup import convert_timestamp, format_timestamp, parse_timestamp


class ParseTimestampTests(unittest.TestCase):
    def test_iso_with_offset(self):
        parsed = parse_timestamp("2026-12-12T09:20:00+08:00")
        self.assertEqual(parsed.utcoffset().total_seconds(), 8 * 3600)
        self.assertEqual(parsed.hour, 9)

    def test_iso_with_z_suffix(self):
        parsed = parse_timestamp("2026-12-12T01:20:00Z")
        self.assertEqual(parsed, datetime(2026, 12, 12, 1, 20, tzinfo=timezone.utc))

    def test_naive_iso_assumed_utc(self):
        parsed = parse_timestamp("2026-12-12T01:20:00")
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_epoch_seconds_number_and_string(self):
        expected = datetime(2026, 12, 12, 13, 0, tzinfo=timezone.utc)
        self.assertEqual(parse_timestamp(1797080400), expected)
        self.assertEqual(parse_timestamp("1797080400"), expected)
        self.assertEqual(parse_timestamp(1797080400.0), expected)

    def test_basic_format_date(self):
        self.assertEqual(
            parse_timestamp("20261212"),
            datetime(2026, 12, 12, tzinfo=timezone.utc),
        )

    def test_datetime_passthrough(self):
        moment = datetime(2026, 12, 12, 9, 20, tzinfo=timezone.utc)
        self.assertEqual(parse_timestamp(moment), moment)
        naive = datetime(2026, 12, 12, 9, 20)
        self.assertEqual(parse_timestamp(naive).tzinfo, timezone.utc)

    def test_unparseable_returns_none(self):
        for value in (None, "", "  ", "not a time", "20261340", True, [], {}):
            with self.subTest(value=value):
                self.assertIsNone(parse_timestamp(value))


class ConvertTimestampTests(unittest.TestCase):
    def test_utc_to_shanghai_default(self):
        self.assertEqual(
            convert_timestamp("2026-12-12T01:20:00Z"),
            "2026-12-12T09:20:00+08:00",
        )

    def test_shanghai_to_utc(self):
        self.assertEqual(
            convert_timestamp("2026-12-12T09:20:00+08:00", "UTC"),
            "2026-12-12T01:20:00+00:00",
        )

    def test_epoch_to_shanghai(self):
        self.assertEqual(
            convert_timestamp(1797080400),
            "2026-12-12T21:00:00+08:00",
        )

    def test_other_zone(self):
        self.assertEqual(
            convert_timestamp("2026-12-12T01:20:00Z", "Asia/Tokyo"),
            "2026-12-12T10:20:00+09:00",
        )

    def test_unparseable_returns_none(self):
        self.assertIsNone(convert_timestamp("garbage"))

    def test_unknown_timezone_raises(self):
        with self.assertRaises(ValueError):
            format_timestamp(datetime.now(timezone.utc), "Mars/Olympus")
        with self.assertRaises(ValueError):
            convert_timestamp("2026-12-12T01:20:00Z", "Not/AZone")


if __name__ == "__main__":
    unittest.main()
