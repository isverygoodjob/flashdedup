"""Timestamp parsing and timezone conversion for feed items.

News feeds are inconsistent about timestamps: some send ISO 8601 with
an offset (``2026-12-12T09:20:00+08:00``), some send UTC with a ``Z``
suffix, and some send epoch seconds.  :func:`parse_timestamp` accepts
all of those and always returns a timezone-aware :class:`datetime`;
:func:`format_timestamp` renders one in a chosen zone -- by default
``Asia/Shanghai``, because that is the zone the maintainer reads the
pushes in -- using the standard library's :mod:`zoneinfo`, so no
third-party tz database package is needed on systems that ship one.
"""

from __future__ import annotations

import re
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

__all__ = [
    "DEFAULT_TIMEZONE",
    "convert_timestamp",
    "format_timestamp",
    "parse_timestamp",
]

#: Zone used for display unless another one is requested.
DEFAULT_TIMEZONE = "Asia/Shanghai"

# A bare run of digits is treated as epoch seconds only when it is
# long enough to be a plausible modern timestamp (2001-09-09 onwards
# has 10 digits; 9 digits reaches back to 2001).  An 8-digit string is
# treated as a basic-format date (``20261212``) instead.
_EPOCH_RE = re.compile(r"^-?\d{9,}(?:\.\d+)?$")


def parse_timestamp(value: object) -> datetime | None:
    """Parse *value* into a timezone-aware :class:`datetime`.

    Accepted inputs:

    * an aware or naive :class:`datetime` (naive is assumed to be UTC);
    * epoch seconds as ``int``/``float`` or as a numeric string;
    * an ISO 8601 string, with ``Z`` or an explicit offset; a naive
      ISO string is assumed to be UTC, and a bare date means midnight
      UTC;
    * an RFC 822 date, as used by RSS ``pubDate`` fields
      (``Sat, 12 Dec 2026 09:20:00 +0800``).

    Anything else -- ``None``, an empty string, unparseable text --
    returns ``None`` instead of raising, so one malformed item in a
    feed does not abort the whole run.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    if isinstance(value, bool):  # bool is an int subclass; never a timestamp
        return None
    if isinstance(value, (int, float)):
        return _from_epoch(float(value))
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if _EPOCH_RE.match(text):
            return _from_epoch(float(text))
        if re.fullmatch(r"\d{8}", text):
            # Basic-format date; parsed manually because
            # datetime.fromisoformat only accepts it from Python 3.11.
            try:
                return datetime.strptime(text, "%Y%m%d").replace(
                    tzinfo=timezone.utc
                )
            except ValueError:
                return None
        iso_text = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
        try:
            parsed = datetime.fromisoformat(iso_text)
        except ValueError:
            # RSS pubDate and other RFC 822 dates.
            try:
                parsed = parsedate_to_datetime(text)
            except (TypeError, ValueError):
                return None
            if parsed is None:
                return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    return None


def _from_epoch(seconds: float) -> datetime | None:
    try:
        return datetime.fromtimestamp(seconds, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def format_timestamp(
    moment: datetime, tz_name: str = DEFAULT_TIMEZONE, *, timespec: str = "seconds"
) -> str:
    """Render *moment* as ISO 8601 in the zone named *tz_name*.

    Raises :class:`ValueError` for an unknown zone name so a typo on
    the command line fails loudly instead of silently printing UTC.
    """
    try:
        zone = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"unknown timezone: {tz_name!r}") from exc
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(zone).isoformat(timespec=timespec)


def convert_timestamp(value: object, tz_name: str = DEFAULT_TIMEZONE) -> str | None:
    """Parse *value* and re-render it in *tz_name*, or return ``None``.

    >>> convert_timestamp("2026-12-12T01:20:00Z")
    '2026-12-12T09:20:00+08:00'
    """
    parsed = parse_timestamp(value)
    if parsed is None:
        return None
    return format_timestamp(parsed, tz_name)
