from alarmclock.models import Alarm, Recurrence
from alarmclock.storage import AlarmStore


def _make_alarm(label="Wake up"):
    return Alarm.create(label=label, hour=7, minute=0, recurrence=Recurrence.DAILY)


def test_list_alarms_empty_when_file_missing(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    assert store.list_alarms() == []


def test_add_then_list_returns_alarm(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    alarm = _make_alarm()
    store.add(alarm)
    assert store.list_alarms() == [alarm]


def test_add_persists_across_store_instances(tmp_path):
    path = tmp_path / "alarms.json"
    AlarmStore(path).add(_make_alarm())
    assert len(AlarmStore(path).list_alarms()) == 1


def test_get_returns_matching_alarm(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    alarm = _make_alarm()
    store.add(alarm)
    assert store.get(alarm.id) == alarm


def test_get_returns_none_when_missing(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    assert store.get("does-not-exist") is None


def test_remove_deletes_alarm_and_returns_true(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    alarm = _make_alarm()
    store.add(alarm)
    assert store.remove(alarm.id) is True
    assert store.list_alarms() == []


def test_remove_returns_false_when_missing(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    assert store.remove("does-not-exist") is False


def test_update_persists_changes(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    alarm = _make_alarm()
    store.add(alarm)
    alarm.enabled = False
    assert store.update(alarm) is True
    assert store.get(alarm.id).enabled is False


def test_update_returns_false_when_missing(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    assert store.update(_make_alarm()) is False
