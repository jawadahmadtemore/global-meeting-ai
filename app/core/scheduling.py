"""Date/time parsing for scheduled meetings and task deadlines.

Accepted schedule formats (interpreted in the configured timezone,
default Asia/Kabul):
  2026-12-12 15:30      2026-12-12T15:30
  12/12/2026 15:30      12-12-2026 15:30
  today 15:30           tomorrow 15:30
  +2h   +30m   +1d      (relative to now)
Returns timezone-aware datetimes in UTC.
"""
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DEFAULT_TZ = "Asia/Kabul"


def _tz(name: str):
    try:
        return ZoneInfo(name or DEFAULT_TZ)
    except Exception:
        return ZoneInfo(DEFAULT_TZ)


def parse_schedule_datetime(text: str, tz_name: str = DEFAULT_TZ, now: datetime | None = None) -> datetime:
    """Parse a user-supplied schedule time. Raises ValueError with a helpful message."""
    if not text or not text.strip():
        raise ValueError("Empty date/time.")
    tz = _tz(tz_name)
    now_local = (now.astimezone(tz) if now else datetime.now(tz))
    raw = text.strip().lower()

    m = re.fullmatch(r"\+(\d+)\s*([mhd])", raw)
    if m:
        amount, unit = int(m.group(1)), m.group(2)
        delta = {"m": timedelta(minutes=amount), "h": timedelta(hours=amount), "d": timedelta(days=amount)}[unit]
        return (now_local + delta).astimezone(timezone.utc)

    for word, days in (("today", 0), ("tomorrow", 1), ("نن", 0), ("سبا", 1)):
        if raw.startswith(word):
            rest = raw[len(word):].strip()
            t = _parse_time(rest)
            if t is None:
                raise ValueError(f"Could not read the time. Example: tomorrow 15:30")
            base = (now_local + timedelta(days=days)).replace(
                hour=t[0], minute=t[1], second=0, microsecond=0)
            return base.astimezone(timezone.utc)

    formats = ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S",
               "%d/%m/%Y %H:%M", "%d-%m-%Y %H:%M", "%Y/%m/%d %H:%M")
    for fmt in formats:
        try:
            dt = datetime.strptime(raw, fmt).replace(tzinfo=tz)
            return dt.astimezone(timezone.utc)
        except ValueError:
            continue
    raise ValueError(
        "Could not read that date/time. Use e.g. 2026-12-12 15:30, "
        "tomorrow 15:30, or +2h.")


def _parse_time(text: str):
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", text or "")
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if h > 23 or mi > 59:
        return None
    return h, mi


def parse_deadline(text: str, tz_name: str = DEFAULT_TZ, now: datetime | None = None) -> datetime | None:
    """Best-effort parse of an AI-extracted deadline string. None if unparseable.

    Handles ISO dates, '2026-12-12', '12 Dec 2026', 'tomorrow', weekday names
    are intentionally NOT guessed (returns None) to avoid wrong reminders.
    """
    if not text or not str(text).strip():
        return None
    tz = _tz(tz_name)
    raw = str(text).strip()
    try:
        return parse_schedule_datetime(raw, tz_name, now)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            dt = datetime.strptime(raw, fmt).replace(hour=9, minute=0, tzinfo=tz)
            return dt.astimezone(timezone.utc)
        except ValueError:
            continue
    low = raw.lower()
    if low in ("today", "نن"):
        base = (now.astimezone(tz) if now else datetime.now(tz)).replace(hour=18, minute=0, second=0, microsecond=0)
        return base.astimezone(timezone.utc)
    if low in ("tomorrow", "سبا"):
        base = ((now.astimezone(tz) if now else datetime.now(tz)) + timedelta(days=1)).replace(
            hour=9, minute=0, second=0, microsecond=0)
        return base.astimezone(timezone.utc)
    return None


def format_local(dt: datetime, tz_name: str = DEFAULT_TZ) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_tz(tz_name)).strftime("%Y-%m-%d %H:%M")
