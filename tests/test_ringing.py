from datetime import datetime, timedelta

from alarmclock.ringing import RingingStore


def test_get_active_returns_none_when_queue_empty(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    assert store.get_active() is None


def test_enqueue_then_get_active_returns_entry(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    entry = store.enqueue("abc123", now)
    assert entry.alarm_id == "abc123"
    assert entry.started_at == now.isoformat()
    assert entry.snoozed_until is None
    assert store.get_active() == entry


def test_second_enqueue_stays_queued_behind_first(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    first = store.enqueue("abc123", now)
    store.enqueue("def456", now)
    assert store.get_active() == first
    assert [e.alarm_id for e in store.list_all()] == ["abc123", "def456"]


def test_dismiss_active_removes_front_entry_and_promotes_next(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    store.enqueue("abc123", now)
    store.enqueue("def456", now)
    dismissed = store.dismiss_active()
    assert dismissed.alarm_id == "abc123"
    assert store.get_active().alarm_id == "def456"


def test_dismiss_active_returns_none_when_queue_empty(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    assert store.dismiss_active() is None


def test_snooze_active_sets_snoozed_until_and_cedes_active_slot(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    store.enqueue("abc123", now)
    store.enqueue("def456", now)
    snoozed = store.snooze_active(9, now)
    assert snoozed.alarm_id == "abc123"
    assert snoozed.snoozed_until == (now + timedelta(minutes=9)).isoformat()
    assert store.get_active().alarm_id == "def456"


def test_snooze_active_returns_none_when_queue_empty(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    assert store.snooze_active(9, datetime(2026, 7, 16, 7, 0)) is None


def test_promote_expired_snoozes_clears_snooze_and_returns_ids(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    store.enqueue("abc123", now)
    store.snooze_active(9, now)
    later = now + timedelta(minutes=10)
    promoted = store.promote_expired_snoozes(later)
    assert promoted == ["abc123"]
    entry = store.get_active()
    assert entry.alarm_id == "abc123"
    assert entry.snoozed_until is None
    assert entry.started_at == later.isoformat()


def test_promote_expired_snoozes_leaves_future_snoozes_untouched(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    store.enqueue("abc123", now)
    store.snooze_active(9, now)
    promoted = store.promote_expired_snoozes(now + timedelta(minutes=1))
    assert promoted == []
    assert store.get_active() is None


def test_clear_all_empties_queue(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    store.enqueue("abc123", datetime(2026, 7, 16, 7, 0))
    store.clear_all()
    assert store.list_all() == []
    assert store.get_active() is None
