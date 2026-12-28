"""flashdedup: deduplicate financial news flashes and RSS-style items.

Standard-library-only, Python 3.10+.  The public API is:

>>> from flashdedup import deduplicate
>>> items = [
...     {"title": "央行开展逆回购操作，维护流动性合理充裕"},
...     {"title": "央行开展逆回购操作 维护流动性合理充裕！"},
...     {"title": "港股恒生指数收盘上涨，科技股领涨"},
... ]
>>> [item["title"] for item in deduplicate(items)]
['央行开展逆回购操作，维护流动性合理充裕', '港股恒生指数收盘上涨，科技股领涨']
"""

from .core import (
    DEFAULT_TEXT_FIELDS,
    DEFAULT_THRESHOLD,
    DedupReport,
    deduplicate,
    deduplicate_with_report,
    filter_by_keywords,
    item_text,
    jaccard_similarity,
    normalize_text,
    shingles,
    similarity,
    tokenize,
)
from .csvio import dump_csv, parse_csv
from .feeds import parse_feed
from .timeutil import (
    DEFAULT_TIMEZONE,
    convert_timestamp,
    format_timestamp,
    parse_timestamp,
)

__version__ = "0.3.0"

__all__ = [
    "DEFAULT_TEXT_FIELDS",
    "DEFAULT_THRESHOLD",
    "DEFAULT_TIMEZONE",
    "DedupReport",
    "__version__",
    "convert_timestamp",
    "deduplicate",
    "dump_csv",
    "deduplicate_with_report",
    "filter_by_keywords",
    "format_timestamp",
    "item_text",
    "jaccard_similarity",
    "normalize_text",
    "parse_csv",
    "parse_feed",
    "parse_timestamp",
    "shingles",
    "similarity",
    "tokenize",
]
