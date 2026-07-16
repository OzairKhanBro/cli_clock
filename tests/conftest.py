import pytest


@pytest.fixture
def isolated_config_dir(tmp_path, monkeypatch):
    """Point ALARMCLOCK_CONFIG_DIR at a throwaway directory for the duration of a test."""
    config_dir = tmp_path / "alarmclock-config"
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(config_dir))
    return config_dir
