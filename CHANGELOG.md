# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - 2026-12-28

### Added

- CSV input and output (`flashdedup.parse_csv` / `flashdedup.dump_csv`):
  header-row CSV parses into the same item dicts as JSONL/RSS (UTF-8 BOM
  tolerated, blank lines skipped, malformed rows raise `ValueError`
  with the line number); writing takes the union of item keys in
  first-seen order as the header, so `time_local` becomes its own
  column and nested values are written as JSON.
- CLI `--input-format csv` (auto-detected for `.csv` files) and
  `--output-format {auto,jsonl,csv}` (auto = CSV when the output file
  name ends in `.csv`). Includes an invented `examples/sample.csv`.

## [0.2.0] - 2026-12-14

### Added

- RSS 2.0 and Atom feed parsing (`flashdedup.parse_feed`): extracts
  `title`, `text`, `url`, `time`, `id` and `source` per item, strips
  HTML markup from descriptions, and raises `ValueError` on malformed
  or unsupported XML instead of silently returning no items.
- CLI `--input-format {auto,jsonl,rss,atom}` (default `auto`): XML
  input is parsed as a feed, anything else as JSONL; output stays
  JSONL. Includes an invented `examples/sample.rss`.
- RFC 822 timestamp parsing (RSS `pubDate`, e.g.
  `Sat, 12 Dec 2026 09:20:00 +0800`) in `parse_timestamp`, so feed
  times convert to the display timezone like ISO 8601 ones.

## [0.1.0] - 2026-12-12

### Added

- Initial release.
- Text normalisation for exact-duplicate detection: Unicode NFKC
  (full/half width), case folding, Chinese and English punctuation,
  and whitespace collapsing.
- Near-duplicate detection via token shingles and Jaccard similarity
  with a configurable threshold; CJK characters tokenise individually,
  so spaceless Chinese headlines work.
- Optional keyword include/exclude filtering.
- Timestamp parsing (ISO 8601 with offset or `Z`, epoch seconds) and
  conversion to a display timezone (default `Asia/Shanghai`) via
  `zoneinfo`.
- `flashdedup` command-line tool reading and writing JSONL, with
  `--threshold`, `--include`, `--exclude`, `--field`, `--keep`,
  `--timezone`, `--time-field`, `--no-time-conversion` and `--stats`
  options.
- Unit tests (`unittest`, standard library only) and a sample input
  file under `examples/`.
