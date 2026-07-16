from datetime import datetime

from alarmclock.models import Alarm, Recurrence
from alarmclock.scheduler import is_due, next_fire_time


def test_next_fire_time_today_if_not_yet_passed():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    now = datetime(2026, 7, 16, 8, 0)  # Thursday
    assert next_fire_time(alarm, now) == datetime(2026, 7, 16, 9, 0)


def test_next_fire_time_tomorrow_if_today_passed():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    now = datetime(2026, 7, 16, 10, 0)  # Thursday, past 9am
    assert next_fire_time(alarm, now) == datetime(2026, 7, 17, 9, 0)


def test_next_fire_time_disabled_returns_none():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    alarm.enabled = False
    now = datetime(2026, 7, 16, 8, 0)
    assert next_fire_time(alarm, now) is None


def test_next_fire_time_once_already_fired_returns_none():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.ONCE)
    alarm.last_fired_date = "2026-07-16"
    now = datetime(2026, 7, 16, 8, 0)
    assert next_fire_time(alarm, now) is None


def test_next_fire_time_weekdays_skips_weekend():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.WEEKDAYS)
    now = datetime(2026, 7, 17, 10, 0)  # Friday, past 9am
    assert next_fire_time(alarm, now) == datetime(2026, 7, 20, 9, 0)


def test_next_fire_time_custom_days_picks_matching_weekday():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.CUSTOM, days=[1, 3])
    now = datetime(2026, 7, 16, 8, 0)  # Thursday
    assert next_fire_time(alarm, now) == datetime(2026, 7, 16, 9, 0)


def test_next_fire_time_skips_day_already_fired_today():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    alarm.last_fired_date = "2026-07-16"
    now = datetime(2026, 7, 16, 9, 0)
    assert next_fire_time(alarm, now) == datetime(2026, 7, 17, 9, 0)


def test_is_due_true_at_exact_minute():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    now = datetime(2026, 7, 16, 9, 0, 42)
    assert is_due(alarm, now) is True


def test_is_due_false_before_target_minute():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    now = datetime(2026, 7, 16, 8, 59)
    assert is_due(alarm, now) is False


def test_is_due_false_when_disabled():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    alarm.enabled = False
    now = datetime(2026, 7, 16, 9, 0)
    assert is_due(alarm, now) is False


def test_is_due_false_if_already_fired_today():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    alarm.last_fired_date = "2026-07-16"
    now = datetime(2026, 7, 16, 9, 0)
    assert is_due(alarm, now) is False
