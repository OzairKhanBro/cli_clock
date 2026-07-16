from datetime import datetime
from unittest.mock import patch

from typer.testing import CliRunner

from alarmclock.cli import app
from alarmclock.ringing import RingingStore
from alarmclock.storage import AlarmStore

runner = CliRunner()


def test_add_creates_alarm(isolated_config_dir):
    result = runner.invoke(app, ["add", "07:30", "--label", "Wake up", "--repeat", "daily"])
    assert result.exit_code == 0
    assert "Added alarm" in result.stdout
    from alarmclock.paths import alarms_file

    alarms = AlarmStore(alarms_file()).list_alarms()
    assert len(alarms) == 1
    assert alarms[0].label == "Wake up"


def test_add_rejects_invalid_time(isolated_config_dir):
    result = runner.invoke(app, ["add", "25:00", "--label", "Bad"])
    assert result.exit_code != 0


def test_list_shows_added_alarms(isolated_config_dir):
    runner.invoke(app, ["add", "07:30", "--label", "Wake up", "--repeat", "daily"])
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    assert "Wake up" in result.stdout
    assert "07:30" in result.stdout


def test_remove_deletes_alarm(isolated_config_dir):
    runner.invoke(app, ["add", "07:30", "--label", "Wake up"])
    from alarmclock.paths import alarms_file

    alarm_id = AlarmStore(alarms_file()).list_alarms()[0].id
    result = runner.invoke(app, ["remove", alarm_id])
    assert result.exit_code == 0
    assert AlarmStore(alarms_file()).list_alarms() == []


def test_remove_unknown_id_fails(isolated_config_dir):
    result = runner.invoke(app, ["remove", "does-not-exist"])
    assert result.exit_code != 0


def test_disable_then_enable_alarm(isolated_config_dir):
    runner.invoke(app, ["add", "07:30", "--label", "Wake up"])
    from alarmclock.paths import alarms_file

    store = AlarmStore(alarms_file())
    alarm_id = store.list_alarms()[0].id

    runner.invoke(app, ["disable", alarm_id])
    assert store.get(alarm_id).enabled is False

    runner.invoke(app, ["enable", alarm_id])
    assert store.get(alarm_id).enabled is True


def test_dashboard_command_registered(isolated_config_dir):
    with patch("alarmclock.cli.run_dashboard") as mock_run:
        result = runner.invoke(app, ["dashboard", "--iterations", "1"])
    assert result.exit_code == 0
    mock_run.assert_called_once_with(iterations=1)


def test_daemon_status_reports_not_running(isolated_config_dir):
    result = runner.invoke(app, ["daemon", "status"])
    assert result.exit_code == 0
    assert "not running" in result.stdout.lower()


def test_daemon_start_then_stop(isolated_config_dir):
    start_result = runner.invoke(app, ["daemon", "start"])
    assert start_result.exit_code == 0
    assert "started" in start_result.stdout.lower()

    status_result = runner.invoke(app, ["daemon", "status"])
    assert "running" in status_result.stdout.lower()

    stop_result = runner.invoke(app, ["daemon", "stop"])
    assert stop_result.exit_code == 0
    assert "stopped" in stop_result.stdout.lower()


def test_snooze_with_no_ringing_alarm_fails(isolated_config_dir):
    result = runner.invoke(app, ["snooze"])
    assert result.exit_code != 0
    assert "no alarm" in result.stdout.lower()


def test_snooze_ringing_alarm_succeeds(isolated_config_dir):
    from alarmclock.paths import ringing_file

    RingingStore(ringing_file()).enqueue("abc123", datetime(2026, 7, 16, 7, 0))
    result = runner.invoke(app, ["snooze", "--minutes", "5"])
    assert result.exit_code == 0
    assert "snoozed" in result.stdout.lower()


def test_stop_with_no_ringing_alarm_fails(isolated_config_dir):
    result = runner.invoke(app, ["stop"])
    assert result.exit_code != 0


def test_stop_dismisses_ringing_alarm(isolated_config_dir):
    from alarmclock.paths import ringing_file

    ringing = RingingStore(ringing_file())
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))
    result = runner.invoke(app, ["stop"])
    assert result.exit_code == 0
    assert ringing.get_active() is None


def test_stop_auto_deletes_once_alarm_after_dismissal(isolated_config_dir):
    from alarmclock.paths import alarms_file, ringing_file
    from alarmclock.storage import AlarmStore

    runner.invoke(app, ["add", "07:30", "--label", "Flight", "--repeat", "once"])
    alarm_id = AlarmStore(alarms_file()).list_alarms()[0].id

    RingingStore(ringing_file()).enqueue(alarm_id, datetime(2026, 7, 16, 7, 30))
    result = runner.invoke(app, ["stop"])
    assert result.exit_code == 0
    assert AlarmStore(alarms_file()).get(alarm_id) is None


def test_stop_keeps_recurring_alarm_after_dismissal(isolated_config_dir):
    from alarmclock.paths import alarms_file, ringing_file
    from alarmclock.storage import AlarmStore

    runner.invoke(app, ["add", "07:30", "--label", "Wake up", "--repeat", "daily"])
    alarm_id = AlarmStore(alarms_file()).list_alarms()[0].id

    RingingStore(ringing_file()).enqueue(alarm_id, datetime(2026, 7, 16, 7, 30))
    result = runner.invoke(app, ["stop"])
    assert result.exit_code == 0
    assert AlarmStore(alarms_file()).get(alarm_id) is not None


def test_daemon_install_then_uninstall(isolated_config_dir):
    with patch("alarmclock.cli.service_module.install") as mock_install, \
         patch("alarmclock.cli.service_module.uninstall") as mock_uninstall:
        install_result = runner.invoke(app, ["daemon", "install"])
        assert install_result.exit_code == 0
        mock_install.assert_called_once()

        uninstall_result = runner.invoke(app, ["daemon", "uninstall"])
        assert uninstall_result.exit_code == 0
        mock_uninstall.assert_called_once()
