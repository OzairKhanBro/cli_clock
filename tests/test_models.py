import pytest

from alarmclock.models import (
    Alarm,
    Recurrence,
    parse_recurrence_spec,
    parse_time_spec,
)


def test_parse_time_spec_valid():
    assert parse_time_spec("07:30") == (7, 30)
    assert parse_time_spec("23:59") == (23, 59)
    assert parse_time_spec("00:00") == (0, 0)


@pytest.mark.parametrize("spec", ["7-30", "24:00", "07:60", "not-a-time"])
def test_parse_time_spec_invalid_raises(spec):
    with pytest.raises(ValueError):
        parse_time_spec(spec)


def test_parse_recurrence_spec_once():
    assert parse_recurrence_spec("once") == (Recurrence.ONCE, [])


def test_parse_recurrence_spec_daily():
    assert parse_recurrence_spec("daily") == (Recurrence.DAILY, [])


def test_parse_recurrence_spec_weekdays():
    assert parse_recurrence_spec("weekdays") == (Recurrence.WEEKDAYS, [])


def test_parse_recurrence_spec_custom_days():
    recurrence, days = parse_recurrence_spec("mon,wed,fri")
    assert recurrence == Recurrence.CUSTOM
    assert days == [0, 2, 4]


def test_parse_recurrence_spec_unknown_day_raises():
    with pytest.raises(ValueError):
        parse_recurrence_spec("mon,funday")


def test_parse_recurrence_spec_empty_raises():
    with pytest.raises(ValueError):
        parse_recurrence_spec("")


def test_alarm_create_generates_id_and_defaults():
    alarm = Alarm.create(label="Wake up", hour=7, minute=30, recurrence=Recurrence.DAILY)
    assert alarm.label == "Wake up"
    assert alarm.hour == 7
    assert alarm.minute == 30
    assert alarm.recurrence == Recurrence.DAILY
    assert alarm.enabled is True
    assert alarm.days == []
    assert alarm.last_fired_date is None
    assert isinstance(alarm.id, str) and len(alarm.id) > 0


def test_alarm_create_rejects_invalid_hour_or_minute():
    with pytest.raises(ValueError):
        Alarm.create(label="x", hour=24, minute=0, recurrence=Recurrence.ONCE)
    with pytest.raises(ValueError):
        Alarm.create(label="x", hour=0, minute=60, recurrence=Recurrence.ONCE)


def test_alarm_round_trips_through_dict():
    original = Alarm.create(
        label="Gym", hour=6, minute=15, recurrence=Recurrence.CUSTOM, days=[0, 2, 4]
    )
    restored = Alarm.from_dict(original.to_dict())
    assert restored == original


def test_alarm_to_dict_serializes_recurrence_as_plain_string():
    alarm = Alarm.create(label="Gym", hour=6, minute=15, recurrence=Recurrence.WEEKDAYS)
    assert alarm.to_dict()["recurrence"] == "weekdays"
