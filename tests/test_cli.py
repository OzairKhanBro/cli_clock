from unittest.mock import patch

from typer.testing import CliRunner

from alarmclock.cli import app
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
