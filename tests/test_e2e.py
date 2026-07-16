from datetime import datetime

from typer.testing import CliRunner

from alarmclock.cli import app
from alarmclock.paths import alarms_file, ringing_file
from alarmclock.ringing import RingingStore
from alarmclock.storage import AlarmStore

runner = CliRunner()


def test_full_alarm_lifecycle_via_cli(isolated_config_dir):
    add_result = runner.invoke(
        app, ["add", "07:30", "--label", "Standup", "--repeat", "weekdays"]
    )
    assert add_result.exit_code == 0

    alarm_id = AlarmStore(alarms_file()).list_alarms()[0].id

    list_result = runner.invoke(app, ["list"])
    assert "Standup" in list_result.stdout

    disable_result = runner.invoke(app, ["disable", alarm_id])
    assert disable_result.exit_code == 0
    assert AlarmStore(alarms_file()).get(alarm_id).enabled is False

    RingingStore(ringing_file()).enqueue(alarm_id, datetime(2026, 7, 16, 7, 30))
    snooze_result = runner.invoke(app, ["snooze", "--minutes", "5"])
    assert snooze_result.exit_code == 0
    assert RingingStore(ringing_file()).get_active() is None  # snoozed, so not active

    stop_result = runner.invoke(app, ["stop"])
    assert stop_result.exit_code != 0  # nothing active to dismiss while snoozed

    remove_result = runner.invoke(app, ["remove", alarm_id])
    assert remove_result.exit_code == 0
    assert AlarmStore(alarms_file()).list_alarms() == []
