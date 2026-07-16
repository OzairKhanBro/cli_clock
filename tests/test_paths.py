from alarmclock import paths


def test_get_config_dir_creates_directory(isolated_config_dir):
    result = paths.get_config_dir()
    assert result == isolated_config_dir
    assert result.is_dir()


def test_alarms_file_is_inside_config_dir(isolated_config_dir):
    assert paths.alarms_file() == isolated_config_dir / "alarms.json"


def test_ringing_file_is_inside_config_dir(isolated_config_dir):
    assert paths.ringing_file() == isolated_config_dir / "ringing.json"


def test_pid_and_log_files_are_inside_config_dir(isolated_config_dir):
    assert paths.pid_file() == isolated_config_dir / "daemon.pid"
    assert paths.log_file() == isolated_config_dir / "daemon.log"
