from datetime import datetime
from unittest.mock import patch

from rich.console import Console

from alarmclock.dashboard import render, run_dashboard
from alarmclock.models import Alarm, Recurrence
from alarmclock.ringing import RingingStore
from alarmclock.storage import AlarmStore


def _render_to_text(renderable) -> str:
    console = Console(record=True, width=100)
    console.print(renderable)
    return console.export_text()


def test_render_shows_alarm_list(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    store.add(Alarm.create(label="Wake up", hour=7, minute=0, recurrence=Recurrence.DAILY))
    ringing = RingingStore(tmp_path / "ringing.json")

    text = _render_to_text(render(store, ringing, datetime(2026, 7, 16, 6, 0)))

    assert "Wake up" in text
    assert "07:00" in text


def test_render_shows_ringing_banner_when_alarm_ringing(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    ringing = RingingStore(tmp_path / "ringing.json")
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))

    text = _render_to_text(render(store, ringing, datetime(2026, 7, 16, 7, 0)))

    assert "RINGING" in text
    assert "abc123" in text


def test_render_shows_waiting_hint_when_queue_has_more_than_one(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    ringing = RingingStore(tmp_path / "ringing.json")
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))
    ringing.enqueue("def456", datetime(2026, 7, 16, 7, 0))

    text = _render_to_text(render(store, ringing, datetime(2026, 7, 16, 7, 0)))

    assert "1 more waiting" in text


def test_run_dashboard_stops_after_requested_iterations(tmp_path, monkeypatch):
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(tmp_path))
    with patch("alarmclock.dashboard.read_key_nonblocking", return_value=None) as mock_key:
        run_dashboard(iterations=3)
    assert mock_key.call_count == 3


def test_run_dashboard_snoozes_on_s_keypress(tmp_path, monkeypatch):
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(tmp_path))
    ringing = RingingStore(tmp_path / "ringing.json")
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))

    with patch("alarmclock.dashboard.read_key_nonblocking", return_value="s"):
        run_dashboard(iterations=1)

    assert ringing.get_active() is None


def test_run_dashboard_dismisses_on_d_keypress(tmp_path, monkeypatch):
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(tmp_path))
    ringing = RingingStore(tmp_path / "ringing.json")
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))

    with patch("alarmclock.dashboard.read_key_nonblocking", return_value="d"):
        run_dashboard(iterations=1)

    assert ringing.list_all() == []


def test_run_dashboard_dismiss_auto_deletes_once_alarm(tmp_path, monkeypatch):
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(tmp_path))
    store = AlarmStore(tmp_path / "alarms.json")
    alarm = Alarm.create(label="Flight", hour=7, minute=0, recurrence=Recurrence.ONCE)
    store.add(alarm)
    ringing = RingingStore(tmp_path / "ringing.json")
    ringing.enqueue(alarm.id, datetime(2026, 7, 16, 7, 0))

    with patch("alarmclock.dashboard.read_key_nonblocking", return_value="d"):
        run_dashboard(iterations=1)

    assert store.get(alarm.id) is None


def test_run_dashboard_quits_on_q_keypress(tmp_path, monkeypatch):
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(tmp_path))
    with patch("alarmclock.dashboard.read_key_nonblocking", return_value="q") as mock_key:
        run_dashboard(iterations=5)
    assert mock_key.call_count == 1
