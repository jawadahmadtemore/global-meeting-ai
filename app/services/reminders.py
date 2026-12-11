"""Task deadline reminder logic (pure, unit-testable)."""
from datetime import datetime, timedelta, timezone


def reminder_due(deadline_at, reminded_at, now: datetime, hours_before: int = 24) -> bool:
    if deadline_at is None or reminded_at is not None:
        return False
    if deadline_at.tzinfo is None:
        deadline_at = deadline_at.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    window_start = deadline_at - timedelta(hours=max(0, hours_before))
    # Due from (deadline - hours_before) until 1 day after the deadline;
    # older missed tasks are not reminded to avoid spam after downtime.
    return window_start <= now <= deadline_at + timedelta(days=1)
