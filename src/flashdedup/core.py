"""Core text normalisation, similarity and deduplication logic.

The deduplication strategy is deliberately simple and dependency-free:

1. **Exact duplicates** are found by normalising the text (Unicode NFKC,
   case folding, punctuation and whitespace removal) and comparing the
   resulting strings.  This collapses the differences that news wires
   routinely introduce when the same flash is re-published: full-width
   versus half-width characters, Chinese versus English punctuation,
   extra spaces and different capitalisation.

2. **Near duplicates** are found with a Jaccard similarity over a set of
   token shingles.  Latin-script words become whole tokens; every CJK
   character becomes a token of its own, so Chinese headlines -- which
   have no spaces to split on -- still produce a meaningful token
   stream.  The shingle set contains every token plus every adjacent
   token pair, which makes the score sensitive to word order without
   being brittle about small insertions such as a two-character word
   added in the middle of a headline.

Comparison is greedy: each incoming item is checked against the items
kept so far, which is O(n * k) for n items and k kept items.  That is
comfortable for the size of a news-flash feed (hundreds to a few
thousand items per run) and keeps the behaviour easy to reason about:
the first occurrence wins, unless ``keep="last"`` is requested.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "DEFAULT_TEXT_FIELDS",
    "DEFAULT_THRESHOLD",
    "DedupReport",
    "deduplicate",
    "deduplicate_with_report",
    "filter_by_keywords",
    "item_text",
    "jaccard_similarity",
    "normalize_text",
    "shingles",
    "similarity",
    "tokenize",
]

#: Fields inspected for duplicate detection unless overridden.
DEFAULT_TEXT_FIELDS: tuple[str, ...] = ("title", "text")

#: Default Jaccard similarity at or above which two items are treated
#: as near duplicates.
DEFAULT_THRESHOLD = 0.75

# Characters that carry no meaning for duplicate detection.
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff\u00ad"), None)

# A decimal point between digits (``3.5%``) is meaningful, unlike other
# punctuation, so it is protected while punctuation is stripped.
_DECIMAL_POINT = re.compile(r"(?<=\d)\.(?=\d)")
_DECIMAL_PLACEHOLDER = "\ue000"

# Latin/digit runs stay together (``nvidia``, ``510300``, ``3.5``);
# every other alphanumeric character -- in practice each CJK
# character -- is a token on its own.
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?|[^\W_]", re.UNICODE)


def normalize_text(text: str) -> str:
    """Return a canonical form of *text* for duplicate comparison.

    The normalisation applies, in order:

    * Unicode NFKC compatibility decomposition, which folds full-width
      characters to their half-width forms;
    * removal of zero-width and soft-hyphen characters;
    * case folding (``Nvidia`` and ``NVIDIA`` compare equal);
    * replacement of every punctuation character -- Chinese and
      English alike -- with a space, except a decimal point between
      two digits;
    * collapsing runs of whitespace to a single space and trimming.

    >>> normalize_text("  英伟达（NVIDIA）发布新芯片！ ")
    '英伟达 nvidia 发布新芯片'
    >>> normalize_text("涨幅 ３．５％")
    '涨幅 3.5%'
    """
    if not isinstance(text, str):
        raise TypeError(f"expected str, got {type(text).__name__}")
    normalised = unicodedata.normalize("NFKC", text)
    normalised = normalised.translate(_INVISIBLE)
    normalised = normalised.casefold()
    normalised = _DECIMAL_POINT.sub(_DECIMAL_PLACEHOLDER, normalised)
    # "%" is punctuation by Unicode category but meaningful in a
    # financial headline ("3.5%" is not "3.5"), so it is kept.
    chars = [
        " "
        if char != "%" and unicodedata.category(char).startswith("P")
        else char
        for char in normalised
    ]
    normalised = "".join(chars).replace(_DECIMAL_PLACEHOLDER, ".")
    return " ".join(normalised.split())


def tokenize(text: str) -> list[str]:
    """Split *text* into comparison tokens.

    The text is normalised first.  Runs of ASCII letters/digits (with
    an optional decimal part) form one token each; every remaining
    alphanumeric character forms a token by itself, which is what
    makes spaceless Chinese headlines tokenisable.

    >>> tokenize("英伟达发布 AI 芯片")
    ['英', '伟', '达', '发', '布', 'ai', '芯', '片']
    """
    return _TOKEN_RE.findall(normalize_text(text))


def shingles(text: str) -> frozenset[str]:
    """Return the token-shingle set used for near-duplicate scoring.

    The set contains each token and each adjacent token pair (joined
    with a space, which cannot occur inside a token).  Including the
    pairs rewards matching word order; keeping the unigrams as well
    means a short insertion only costs a few shingles instead of
    breaking every n-gram that spans it.
    """
    tokens = tokenize(text)
    result = set(tokens)
    result.update(
        f"{first} {second}" for first, second in zip(tokens, tokens[1:])
    )
    return frozenset(result)


def jaccard_similarity(first: Iterable[str], second: Iterable[str]) -> float:
    """Return the Jaccard similarity of two collections, in ``[0, 1]``.

    Two empty collections are defined as identical (``1.0``); one empty
    and one non-empty collection score ``0.0``.
    """
    first_set, second_set = set(first), set(second)
    if not first_set and not second_set:
        return 1.0
    if not first_set or not second_set:
        return 0.0
    return len(first_set & second_set) / len(first_set | second_set)


def similarity(first_text: str, second_text: str) -> float:
    """Return the near-duplicate similarity of two raw texts."""
    return jaccard_similarity(shingles(first_text), shingles(second_text))


def item_text(
    item: Mapping[str, Any], fields: Sequence[str] = DEFAULT_TEXT_FIELDS
) -> str:
    """Concatenate the text-bearing *fields* of *item*.

    Missing fields and non-string values are ignored, so items from
    heterogeneous feeds (some with only ``title``, some with only
    ``text``) can be mixed in one run.
    """
    parts = []
    for name in fields:
        value = item.get(name)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())
    return " ".join(parts)


def _normalised_keywords(keywords: Iterable[str] | None) -> list[str]:
    if not keywords:
        return []
    return [word for word in (normalize_text(k) for k in keywords) if word]


def filter_by_keywords(
    items: Iterable[Mapping[str, Any]],
    *,
    include: Iterable[str] | None = None,
    exclude: Iterable[str] | None = None,
    fields: Sequence[str] = DEFAULT_TEXT_FIELDS,
) -> list[Mapping[str, Any]]:
    """Keep items matching the keyword rules.

    If *include* is given, an item must contain at least one of those
    keywords; if *exclude* is given, an item must contain none of
    them.  Matching is done on normalised text, so keywords are
    case-insensitive and punctuation in either the keyword or the item
    does not matter.  Both rules may be combined.
    """
    include_words = _normalised_keywords(include)
    exclude_words = _normalised_keywords(exclude)
    kept: list[Mapping[str, Any]] = []
    for item in items:
        haystack = normalize_text(item_text(item, fields))
        if include_words and not any(word in haystack for word in include_words):
            continue
        if exclude_words and any(word in haystack for word in exclude_words):
            continue
        kept.append(item)
    return kept


@dataclass
class DedupReport:
    """Outcome of a deduplication run, including what was dropped."""

    kept: list[Mapping[str, Any]] = field(default_factory=list)
    duplicates: list[Mapping[str, Any]] = field(default_factory=list)
    filtered: list[Mapping[str, Any]] = field(default_factory=list)

    @property
    def total(self) -> int:
        """Total number of items that went into the run."""
        return len(self.kept) + len(self.duplicates) + len(self.filtered)


def deduplicate_with_report(
    items: Iterable[Mapping[str, Any]],
    *,
    threshold: float = DEFAULT_THRESHOLD,
    include_keywords: Iterable[str] | None = None,
    exclude_keywords: Iterable[str] | None = None,
    fields: Sequence[str] = DEFAULT_TEXT_FIELDS,
    keep: str = "first",
) -> DedupReport:
    """Deduplicate *items* and report kept, duplicate and filtered items.

    ``threshold`` is the Jaccard similarity (0--1) at or above which an
    item counts as a near duplicate of an already kept item; ``1.0``
    therefore only removes exact duplicates after normalisation.
    ``keep="first"`` (the default) retains the earliest occurrence of
    each story, ``keep="last"`` the latest; either way the output
    preserves the original input order.  Items with no text in
    *fields* cannot be judged and are always kept (keyword rules
    still apply to them).
    """
    if not 0.0 <= threshold <= 1.0:
        raise ValueError(f"threshold must be between 0 and 1, got {threshold!r}")
    if keep not in ("first", "last"):
        raise ValueError(f"keep must be 'first' or 'last', got {keep!r}")

    materialised = list(items)
    survivors = filter_by_keywords(
        materialised,
        include=include_keywords,
        exclude=exclude_keywords,
        fields=fields,
    )
    survivor_ids = {id(item) for item in survivors}
    filtered = [item for item in materialised if id(item) not in survivor_ids]

    ordered = survivors if keep == "first" else list(reversed(survivors))
    kept: list[Mapping[str, Any]] = []
    duplicates: list[Mapping[str, Any]] = []
    kept_keys: set[str] = set()
    kept_shingles: list[frozenset[str]] = []

    for item in ordered:
        text = item_text(item, fields)
        key = normalize_text(text)
        if not key:
            kept.append(item)
            continue
        item_shingles = shingles(text)
        is_duplicate = key in kept_keys or any(
            jaccard_similarity(item_shingles, other) >= threshold
            for other in kept_shingles
        )
        if is_duplicate:
            duplicates.append(item)
        else:
            kept.append(item)
            kept_keys.add(key)
            kept_shingles.append(item_shingles)

    if keep == "last":
        kept.reverse()
        duplicates.reverse()
    return DedupReport(kept=kept, duplicates=duplicates, filtered=filtered)


def deduplicate(
    items: Iterable[Mapping[str, Any]],
    *,
    threshold: float = DEFAULT_THRESHOLD,
    include_keywords: Iterable[str] | None = None,
    exclude_keywords: Iterable[str] | None = None,
    fields: Sequence[str] = DEFAULT_TEXT_FIELDS,
    keep: str = "first",
) -> list[Mapping[str, Any]]:
    """Return *items* with exact and near duplicates removed.

    This is the convenience wrapper around
    :func:`deduplicate_with_report` for callers that only need the
    surviving items, in input order.
    """
    report = deduplicate_with_report(
        items,
        threshold=threshold,
        include_keywords=include_keywords,
        exclude_keywords=exclude_keywords,
        fields=fields,
        keep=keep,
    )
    return report.kept
