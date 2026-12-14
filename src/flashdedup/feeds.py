"""RSS 2.0 and Atom feed parsing into flashdedup items.

Many news wires publish RSS or Atom rather than JSONL.  This module
turns such a feed into the same item dictionaries the rest of the
package works with -- ``title``, ``text``, ``url``, ``time`` and, when
the feed provides them, ``id`` and ``source`` -- using only
:mod:`xml.etree.ElementTree` from the standard library.

Only the fields deduplication and display need are extracted; this is
deliberately not a general-purpose feed reader.  HTML markup that
wires commonly embed in descriptions is stripped to plain text, and
the raw timestamp string is passed through untouched (RSS uses
RFC 822 dates, Atom uses ISO 8601; :mod:`flashdedup.timeutil`
understands both).
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from typing import Any

__all__ = ["parse_feed"]

_ATOM_NS = "{http://www.w3.org/2005/Atom}"
# Dublin Core date, used by some RSS feeds instead of pubDate.
_DC_DATE = "{http://purl.org/dc/elements/1.1/}date"
# content:encoded, used by some RSS feeds for the full body.
_CONTENT_ENCODED = "{http://purl.org/rss/1.0/modules/content/}encoded"

_TAG_RE = re.compile(r"<[^>]+>")


def _plain_text(raw: str | None) -> str:
    """Strip HTML tags/entities from feed text and collapse whitespace."""
    if not raw:
        return ""
    without_tags = _TAG_RE.sub(" ", raw)
    return " ".join(html.unescape(without_tags).split())


def _child_text(element: ET.Element, tag: str) -> str:
    child = element.find(tag)
    if child is None:
        return ""
    # itertext() also picks up text nested in inline markup (Atom
    # type="xhtml" content, for example).
    return _plain_text("".join(child.itertext()))


def _parse_rss(root: ET.Element) -> list[dict[str, Any]]:
    channel = root.find("channel")
    if channel is None:
        raise ValueError("RSS feed has no <channel> element")
    source = _child_text(channel, "title")
    items: list[dict[str, Any]] = []
    for entry in channel.findall("item"):
        item: dict[str, Any] = {}
        title = _child_text(entry, "title")
        if title:
            item["title"] = title
        # Prefer the short description; fall back to the full body.
        text = _child_text(entry, "description") or _child_text(
            entry, _CONTENT_ENCODED
        )
        if text:
            item["text"] = text
        link = _child_text(entry, "link")
        if link:
            item["url"] = link
        published = _child_text(entry, "pubDate") or _child_text(
            entry, _DC_DATE
        )
        if published:
            item["time"] = published
        guid = _child_text(entry, "guid")
        if guid:
            item["id"] = guid
        if source:
            item["source"] = source
        items.append(item)
    return items


def _atom_link(entry: ET.Element) -> str:
    """Return the entry's alternate (article) link, if any."""
    fallback = ""
    for link in entry.findall(f"{_ATOM_NS}link"):
        href = (link.get("href") or "").strip()
        if not href:
            continue
        rel = link.get("rel", "alternate")
        if rel == "alternate":
            return href
        if not fallback:
            fallback = href
    return fallback


def _parse_atom(root: ET.Element) -> list[dict[str, Any]]:
    source = _child_text(root, f"{_ATOM_NS}title")
    items: list[dict[str, Any]] = []
    for entry in root.findall(f"{_ATOM_NS}entry"):
        item: dict[str, Any] = {}
        title = _child_text(entry, f"{_ATOM_NS}title")
        if title:
            item["title"] = title
        text = _child_text(entry, f"{_ATOM_NS}summary") or _child_text(
            entry, f"{_ATOM_NS}content"
        )
        if text:
            item["text"] = text
        link = _atom_link(entry)
        if link:
            item["url"] = link
        published = _child_text(entry, f"{_ATOM_NS}published") or _child_text(
            entry, f"{_ATOM_NS}updated"
        )
        if published:
            item["time"] = published
        entry_id = _child_text(entry, f"{_ATOM_NS}id")
        if entry_id:
            item["id"] = entry_id
        if source:
            item["source"] = source
        items.append(item)
    return items


def parse_feed(data: str | bytes) -> list[dict[str, Any]]:
    """Parse an RSS 2.0 or Atom feed into a list of item dicts.

    The format is detected from the root element (``<rss>`` versus
    Atom ``<feed>``).  Each item carries whichever of ``title``,
    ``text``, ``url``, ``time``, ``id`` and ``source`` the feed
    provides, ready to pass to :func:`flashdedup.deduplicate`.

    Raises :class:`ValueError` for malformed XML or a document that is
    neither RSS nor Atom, so a bad feed fails loudly instead of
    silently producing zero items.

    >>> feed = '''<rss version="2.0"><channel><title>Wire</title>
    ... <item><title>央行开展逆回购操作</title>
    ... <link>https://example.com/1</link>
    ... <pubDate>Sat, 12 Dec 2026 09:20:00 +0800</pubDate></item>
    ... </channel></rss>'''
    >>> parse_feed(feed)
    [{'title': '央行开展逆回购操作', 'url': 'https://example.com/1', 'time': 'Sat, 12 Dec 2026 09:20:00 +0800', 'source': 'Wire'}]
    """
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"invalid feed XML: {exc}") from exc
    if root.tag == "rss":
        return _parse_rss(root)
    if root.tag == f"{_ATOM_NS}feed":
        return _parse_atom(root)
    raise ValueError(
        f"unsupported feed format: root element is {root.tag!r}, "
        "expected RSS <rss> or Atom <feed>"
    )
