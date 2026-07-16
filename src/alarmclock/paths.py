import os
from pathlib import Path


def get_config_dir() -> Path:
    override = os.environ.get("ALARMCLOCK_CONFIG_DIR")
    if override:
        config_dir = Path(override)
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
        config_dir = Path(base) / "alarmclock"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def alarms_file() -> Path:
    return get_config_dir() / "alarms.json"


def ringing_file() -> Path:
    return get_config_dir() / "ringing.json"


def pid_file() -> Path:
    return get_config_dir() / "daemon.pid"


def log_file() -> Path:
    return get_config_dir() / "daemon.log"
