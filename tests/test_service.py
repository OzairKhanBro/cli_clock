from unittest.mock import patch

import pytest

from alarmclock import service


@pytest.fixture
def isolated_service_dirs(tmp_path, monkeypatch):
    launchd_dir = tmp_path / "LaunchAgents"
    systemd_dir = tmp_path / "systemd-user"
    monkeypatch.setenv("ALARMCLOCK_LAUNCHD_DIR", str(launchd_dir))
    monkeypatch.setenv("ALARMCLOCK_SYSTEMD_USER_DIR", str(systemd_dir))
    return launchd_dir, systemd_dir


def test_install_writes_plist_and_loads_it_on_darwin(isolated_service_dirs, monkeypatch):
    launchd_dir, _ = isolated_service_dirs
    monkeypatch.setattr(service.platform, "system", lambda: "Darwin")

    with patch.object(service.subprocess, "run") as mock_run, \
         patch.object(service.daemon_module, "stop", return_value=True):
        service.install()

    plist_path = launchd_dir / "com.alarmclock.daemon.plist"
    assert plist_path.exists()
    assert "alarmclock.daemon" in plist_path.read_text()
    mock_run.assert_called_once_with(["launchctl", "load", "-w", str(plist_path)], check=True)


def test_uninstall_stops_daemon_and_removes_plist_on_darwin(isolated_service_dirs, monkeypatch):
    launchd_dir, _ = isolated_service_dirs
    monkeypatch.setattr(service.platform, "system", lambda: "Darwin")
    launchd_dir.mkdir(parents=True)
    plist_path = launchd_dir / "com.alarmclock.daemon.plist"
    plist_path.write_text("<plist/>")

    with patch.object(service.subprocess, "run") as mock_run, \
         patch.object(service.daemon_module, "stop", return_value=True) as mock_stop:
        service.uninstall()

    mock_stop.assert_called_once()
    mock_run.assert_called_once_with(["launchctl", "unload", str(plist_path)], check=False)
    assert not plist_path.exists()


def test_install_writes_unit_and_enables_it_on_linux(isolated_service_dirs, monkeypatch):
    _, systemd_dir = isolated_service_dirs
    monkeypatch.setattr(service.platform, "system", lambda: "Linux")

    with patch.object(service.subprocess, "run") as mock_run, \
         patch.object(service.daemon_module, "stop", return_value=True):
        service.install()

    unit_path = systemd_dir / "alarmclock.service"
    assert unit_path.exists()
    assert "alarmclock.daemon" in unit_path.read_text()
    mock_run.assert_any_call(["systemctl", "--user", "daemon-reload"], check=True)
    mock_run.assert_any_call(
        ["systemctl", "--user", "enable", "--now", "alarmclock.service"], check=True
    )
    assert mock_run.call_count == 2


def test_uninstall_stops_daemon_and_removes_unit_on_linux(isolated_service_dirs, monkeypatch):
    _, systemd_dir = isolated_service_dirs
    monkeypatch.setattr(service.platform, "system", lambda: "Linux")
    systemd_dir.mkdir(parents=True)
    unit_path = systemd_dir / "alarmclock.service"
    unit_path.write_text("[Unit]")

    with patch.object(service.subprocess, "run"), \
         patch.object(service.daemon_module, "stop", return_value=True) as mock_stop:
        service.uninstall()

    mock_stop.assert_called_once()
    assert not unit_path.exists()


def test_install_raises_on_unsupported_platform(isolated_service_dirs, monkeypatch):
    monkeypatch.setattr(service.platform, "system", lambda: "Windows")
    with pytest.raises(NotImplementedError):
        service.install()


def test_is_installed_reflects_plist_presence_on_darwin(isolated_service_dirs, monkeypatch):
    launchd_dir, _ = isolated_service_dirs
    monkeypatch.setattr(service.platform, "system", lambda: "Darwin")
    assert service.is_installed() is False
    launchd_dir.mkdir(parents=True)
    (launchd_dir / "com.alarmclock.daemon.plist").write_text("<plist/>")
    assert service.is_installed() is True
