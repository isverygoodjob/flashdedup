# flashdedup

Deduplicate financial news flashes and RSS-style items — exact
duplicates after text normalisation, near duplicates by token-shingle
Jaccard similarity. Standard library only, Python 3.10+.

The same market flash is often re-published by several wires with
slightly different punctuation, spacing, capitalisation or a word or
two inserted. If you push those flashes to a chat group, a bot or a
dashboard, your readers see the same story three times. `flashdedup`
is the small filter that sits between the feed and the push: it keeps
the first occurrence of each story and drops the repeats, including
Chinese headlines that have no spaces to split on.

## Features

- **Exact-duplicate detection** after normalisation: Unicode NFKC
  (full-width `ＮＶＤＡ` / `３．５％` fold to half-width), case folding,
  Chinese and English punctuation, whitespace collapsing. A decimal
  point between digits and a `%` sign are kept, so `3.5%` does not
  collapse into `3.5`.
- **Near-duplicate detection** with a configurable threshold
  (default `0.75`). Latin-script words tokenise whole; each CJK
  character is its own token, so spaceless Chinese headlines still
  produce a meaningful token stream. Similarity is the Jaccard index
  over token unigrams plus adjacent token pairs.
- **Keyword filtering**: optional include/exclude keyword lists,
  matched case-insensitively on normalised text.
- **Timestamp handling**: parses ISO 8601 (with offset or `Z`), epoch
  seconds and RFC 822 dates (RSS `pubDate`), and can render each
  item's time in a display timezone — `Asia/Shanghai` by default —
  via `zoneinfo`.
- **RSS / Atom input**: parse an RSS 2.0 or Atom feed straight into
  items (`parse_feed`), or point the CLI at a feed file; the format
  is auto-detected.
- **CSV input / output**: header-row CSV (`title,time,source,url`)
  parses into the same items (`parse_csv`) and results can be
  written back as CSV (`dump_csv`), e.g. for spreadsheet workflows.
- **Library + CLI**: use it as a Python package, or as a `flashdedup`
  command that reads JSONL / RSS / Atom / CSV and writes JSONL or CSV.
- **No dependencies.** Everything is built on the standard library.

## Install

From a checkout:

```bash
git clone https://github.com/isverygoodjob/flashdedup.git
cd flashdedup
pip install .
```

Or directly from GitHub:

```bash
pip install git+https://github.com/isverygoodjob/flashdedup.git
```

## CLI usage

Input is JSONL: one JSON object per line, with the headline in
`title` and/or `text`. Other fields (`time`, `source`, `url`, ...)
pass through untouched. The repository ships an invented sample file
at [`examples/sample.jsonl`](examples/sample.jsonl) — 8 sample
headlines, of which 3 are repeats of an earlier story:

```bash
$ flashdedup --stats examples/sample.jsonl
flashdedup: 8 in, 5 kept, 3 duplicates dropped, 0 filtered out
{"title": "央行今日开展七天期逆回购操作，维护流动性合理充裕", "time": "2026-12-12T09:20:00+08:00", "source": "Example Wire", "url": "https://example.com/flash/1", "time_local": "2026-12-12T09:20:00+08:00"}
{"title": "Nvidia unveils next generation AI chip as shares rise in premarket trading", "time": "2026-12-12T13:30:00Z", "source": "Example Wire", "url": "https://example.com/flash/4", "time_local": "2026-12-12T21:30:00+08:00"}
{"title": "港股恒生指数收盘上涨，科技股领涨大市", "time": "2026-12-12T16:10:00+08:00", "source": "Example Wire", "url": "https://example.com/flash/6", "time_local": "2026-12-12T16:10:00+08:00"}
{"title": "Oil prices fall after inventory report shows larger than expected build", "time": "2026-12-12T15:00:00Z", "source": "Example Energy", "url": "https://example.com/flash/7", "time_local": "2026-12-12T23:00:00+08:00"}
{"title": "比特币价格突破关键阻力位，市场关注后续走势", "time": 1797080400, "source": "Example Crypto", "url": "https://example.com/flash/8", "time_local": "2026-12-12T21:00:00+08:00"}
```

(The `--stats` line goes to stderr; the JSONL goes to stdout. Note
`time_local`: UTC and epoch inputs are converted to `Asia/Shanghai`.)

More options — see `flashdedup --help` for the full list:

```bash
# Stricter near-duplicate matching, keyword rules, write to a file
flashdedup --threshold 0.85 --include 芯片,恒生指数 --exclude 广告 \
    feed.jsonl -o deduped.jsonl

# Exact duplicates only
flashdedup --threshold 1.0 feed.jsonl

# Pipe through stdin, keep the latest occurrence, another timezone
cat feed.jsonl | flashdedup --keep last --timezone Asia/Tokyo

# RSS / Atom input (auto-detected; --input-format rss|atom|jsonl to force)
flashdedup --stats examples/sample.rss

# CSV in, CSV out (auto-detected from the .csv extensions;
# --input-format csv / --output-format csv to force)
flashdedup --stats examples/sample.csv -o deduped.csv
```

## Library usage

```python
from flashdedup import deduplicate, similarity, convert_timestamp

items = [
    {"title": "央行开展逆回购操作，维护流动性合理充裕"},
    {"title": "央行开展逆回购操作 维护流动性合理充裕！"},
    {"title": "央行开展逆回购操作，维护市场流动性合理充裕"},
    {"title": "港股恒生指数收盘上涨，科技股领涨"},
]
kept = deduplicate(items)
print([item["title"] for item in kept])
# ['央行开展逆回购操作，维护流动性合理充裕', '港股恒生指数收盘上涨，科技股领涨']

# Tune the threshold, or filter by keyword, per call:
kept = deduplicate(
    items,
    threshold=0.85,
    include_keywords=["芯片", "恒生指数"],
    exclude_keywords=["广告"],
)

print(similarity("央行今日开展逆回购操作维护流动性",
                 "央行今日开展逆回购操作维护市场流动性"))  # 0.833...
print(convert_timestamp("2026-12-12T01:20:00Z"))  # 2026-12-12T09:20:00+08:00
```

`deduplicate_with_report` returns the same result plus the dropped
duplicates and keyword-filtered items, if you want to log what was
removed and why.

Feeds parse into the same item dicts:

```python
from flashdedup import deduplicate, parse_feed

with open("feed.xml", "rb") as handle:
    items = parse_feed(handle.read())   # RSS 2.0 or Atom, auto-detected
kept = deduplicate(items)
```

## How it works

1. Each item's `title`/`text` is normalised (NFKC, case folding,
   punctuation and whitespace removal). Equal normalised strings are
   exact duplicates.
2. Otherwise the item's token shingles — every token plus every
   adjacent token pair — are compared with each kept item's shingles.
   At or above the threshold, it is a near duplicate.
3. Comparison is greedy and order-preserving: the first occurrence of
   a story wins (or the last, with `keep="last"`).

## Limitations

Honest ones, since this is a new, small project:

- **New project, no user base to speak of.** It was written for the
  maintainer's own news-push dedup and published in case it is useful
  to others. There are no download or adoption numbers to report.
- **Surface similarity only.** Reworded stories, synonym swaps and
  Chinese/English translations of the same flash will not be caught;
  there is no embedding or semantic matching.
- **Numbers are just tokens.** Two flashes that differ only in a
  figure (`上涨3%` vs `上涨5%`) can score as near duplicates if the
  rest of the headline is identical. Raise `--threshold` if your
  feed updates figures in place.
- **Greedy O(n·k) comparison** against kept items. Comfortable for
  hundreds to a few thousand items per run; not designed for
  million-item corpora.
- **Stateless per run.** Deduplication happens within one input
  stream. If you poll a feed every minute, keep your own record of
  what you have already pushed and feed new items through together
  with (or checked against) that record.

## Development

```bash
pip install -e .
python -m unittest discover -s tests -v
```

Tests use only `unittest` from the standard library and cover
normalisation, exact and near deduplication (including Chinese
examples), keyword filtering, timezone conversion, RSS/Atom and CSV parsing
and the CLI end to end. CI runs them on Python 3.10, 3.11 and 3.12. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## 中文说明

`flashdedup` 是一个零依赖的 Python 小工具，用来给财经快讯 / RSS
类消息去重：先做文本归一化（全角转半角、大小写、中文与英文标点、
多余空格）抓完全重复，再用词元 shingle 的 Jaccard 相似度抓近似
重复（例如多插入了「市场」二字的同一条快讯）。中文标题没有空格，
因此每个汉字作为一个词元参与比较。可选关键词包含/排除过滤；
时间戳支持 ISO 8601 与 epoch 秒，并可转换为北京时间
（`Asia/Shanghai`）显示。既可作为库 `from flashdedup import
deduplicate` 使用，也可作为命令行工具处理 JSONL：
`flashdedup --stats examples/sample.jsonl`；也支持直接读取 RSS /
Atom 输入（`flashdedup --stats examples/sample.rss`，格式自动识别），
以及 CSV 输入输出（`flashdedup --stats examples/sample.csv -o
deduped.csv`，按 `.csv` 后缀自动识别）。

## License

[MIT](LICENSE) © isverygoodjob
