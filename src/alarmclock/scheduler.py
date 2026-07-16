from __future__ import annotations

from datetime import datetime, timedelta

from alarmclock.models import Alarm, Recurrence

_LOOKAHEAD_DAYS = 8


def _allowed_weekdays(alarm: Alarm) -> set[int] | None:
    if alarm.recurrence == Recurrence.WEEKDAYS:
        return {0, 1, 2, 3, 4}
    if alarm.recurrence == Recurrence.CUSTOM:
        return set(alarm.days)
    return None


def next_fire_time(alarm: Alarm, now: datetime) -> datetime | None:
    if not alarm.enabled:
        return None
    if alarm.recurrence == Recurrence.ONCE and alarm.last_fired_date is not None:
        return None

    allowed = _allowed_weekdays(alarm)
    now_minute = now.replace(second=0, microsecond=0)

    for offset in range(_LOOKAHEAD_DAYS):
        day = now.date() + timedelta(days=offset)
        if allowed is not None and day.weekday() not in allowed:
            continue
        if alarm.last_fired_date == day.isoformat():
            continue
        candidate = datetime(day.year, day.month, day.day, alarm.hour, alarm.minute)
        if candidate < now_minute:
            continue
        return candidate
    return None


def is_due(alarm: Alarm, now: datetime) -> bool:
    fire_time = next_fire_time(alarm, now)
    if fire_time is None:
        return False
    return fire_time == now.replace(second=0, microsecond=0)
