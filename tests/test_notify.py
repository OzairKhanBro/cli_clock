from unittest.mock import patch

from alarmclock import notify


def test_send_notification_calls_plyer_notify():
    with patch.object(notify._plyer_notification, "notify") as mock_notify:
        notify.send_notification("Alarm", "Wake up")
    mock_notify.assert_called_once_with(title="Alarm", message="Wake up", timeout=10)


def test_send_notification_falls_back_on_plyer_failure(capsys):
    with patch.object(notify._plyer_notification, "notify", side_effect=RuntimeError("no backend")):
        notify.send_notification("Alarm", "Wake up")
    assert "[notification] Alarm: Wake up" in capsys.readouterr().out
