import time
from datetime import datetime
from unittest.mock import patch

from alarmclock.daemon import RING_REPEAT_SECONDS, start, status, stop, tick
from alarmclock.models import Alarm, Recurrence
from alarmclock.ringing import RingingStore
from alarmclock.storage import AlarmStore


def _store(tmp_path):
    return AlarmStore(tmp_path / "alarms.json")


def _ringing(tmp_path):
    return RingingStore(tmp_path / "ringing.json")


def test_tick_enqueues_due_alarm_and_rings_it(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    alarm = Alarm.create(label="Wake up", hour=7, minute=0, recurrence=Recurrence.DAILY)
    store.add(alarm)
    now = datetime(2026, 7, 16, 7, 0)

    with patch("alarmclock.daemon.play_sound") as mock_sound, \
         patch("alarmclock.daemon.send_notification") as mock_notify:
        tick(store, ringing, now, last_ring_sound=0.0, monotonic_now=100.0)

    mock_sound.assert_called_once()
    mock_notify.assert_called_once_with("Alarm", "Wake up")
    assert ringing.get_active().alarm_id == alarm.id
    assert store.get(alarm.id).last_fired_date == "2026-07-16"


def test_tick_does_nothing_when_no_alarm_due(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    store.add(Alarm.create(label="Wake up", hour=7, minute=0, recurrence=Recurrence.DAILY))
    now = datetime(2026, 7, 16, 8, 0)

    with patch("alarmclock.daemon.play_sound") as mock_sound:
        tick(store, ringing, now, last_ring_sound=0.0, monotonic_now=100.0)

    mock_sound.assert_not_called()
    assert ringing.get_active() is None


def test_tick_queues_second_alarm_due_while_first_is_ringing(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    first = Alarm.create(label="Wake up", hour=7, minute=0, recurrence=Recurrence.DAILY)
    second = Alarm.create(label="Standup", hour=7, minute=0, recurrence=Recurrence.DAILY)
    store.add(first)
    store.add(second)
    now = datetime(2026, 7, 16, 7, 0)

    with patch("alarmclock.daemon.play_sound"), patch("alarmclock.daemon.send_notification"):
        tick(store, ringing, now, last_ring_sound=0.0, monotonic_now=100.0)

    ids = sorted(e.alarm_id for e in ringing.list_all())
    assert ids == sorted([first.id, second.id])
    assert ringing.get_active().alarm_id in (first.id, second.id)


def test_tick_promotes_next_queued_alarm_after_active_is_dismissed(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))
    ringing.enqueue("def456", datetime(2026, 7, 16, 7, 0))
    ringing.dismiss_active()

    with patch("alarmclock.daemon.play_sound") as mock_sound:
        tick(store, ringing, datetime(2026, 7, 16, 7, 1), last_ring_sound=0.0, monotonic_now=100.0)

    assert ringing.get_active().alarm_id == "def456"
    mock_sound.assert_called_once()


def test_tick_repeats_sound_while_ringing_after_interval_elapses(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))

    with patch("alarmclock.daemon.play_sound") as mock_sound:
        result = tick(
            store,
            ringing,
            datetime(2026, 7, 16, 7, 1),
            last_ring_sound=0.0,
            monotonic_now=RING_REPEAT_SECONDS + 1,
        )

    mock_sound.assert_called_once()
    assert result == RING_REPEAT_SECONDS + 1


def test_tick_does_not_repeat_sound_before_interval_elapses(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))

    with patch("alarmclock.daemon.play_sound") as mock_sound:
        result = tick(
            store, ringing, datetime(2026, 7, 16, 7, 1), last_ring_sound=100.0, monotonic_now=101.0
        )

    mock_sound.assert_not_called()
    assert result == 100.0


def test_tick_resumes_ringing_when_snooze_expires(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    now = datetime(2026, 7, 16, 7, 0)
    ringing.enqueue("abc123", now)
    ringing.snooze_active(9, now)

    with patch("alarmclock.daemon.play_sound") as mock_sound, \
         patch("alarmclock.daemon.send_notification") as mock_notify:
        tick(
            store, ringing, datetime(2026, 7, 16, 7, 9, 1), last_ring_sound=0.0, monotonic_now=500.0
        )

    mock_sound.assert_called_once()
    mock_notify.assert_called_once_with("Alarm", "Snooze ended")
    assert ringing.get_active().snoozed_until is None


def test_tick_stays_quiet_while_snooze_has_not_expired(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    now = datetime(2026, 7, 16, 7, 0)
    ringing.enqueue("abc123", now)
    ringing.snooze_active(9, now)

    with patch("alarmclock.daemon.play_sound") as mock_sound:
        tick(store, ringing, datetime(2026, 7, 16, 7, 5), last_ring_sound=0.0, monotonic_now=500.0)

    mock_sound.assert_not_called()


def test_status_returns_none_when_no_pid_file(isolated_config_dir):
    assert status() is None


def test_start_stop_status_lifecycle(isolated_config_dir):
    pid = start()
    try:
        assert isinstance(pid, int)
        deadline = time.monotonic() + 3
        while status() != pid and time.monotonic() < deadline:
            time.sleep(0.1)
        assert status() == pid
    finally:
        assert stop() is True
        assert status() is None
