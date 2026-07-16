from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path

from alarmclock import daemon as daemon_module

_LAUNCHD_LABEL = "com.alarmclock.daemon"


def _launchd_dir() -> Path:
    override = os.environ.get("ALARMCLOCK_LAUNCHD_DIR")
    return Path(override) if override else Path.home() / "Library" / "LaunchAgents"


def _systemd_user_dir() -> Path:
    override = os.environ.get("ALARMCLOCK_SYSTEMD_USER_DIR")
    return Path(override) if override else Path.home() / ".config" / "systemd" / "user"


def _plist_path() -> Path:
    return _launchd_dir() / f"{_LAUNCHD_LABEL}.plist"


def _systemd_unit_path() -> Path:
    return _systemd_user_dir() / "alarmclock.service"


def _plist_contents() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{_LAUNCHD_LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{sys.executable}</string>
        <string>-m</string>
        <string>alarmclock.daemon</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <false/>
</dict>
</plist>
"""


def _systemd_unit_contents() -> str:
    return f"""[Unit]
Description=alarmclock daemon

[Service]
ExecStart={sys.executable} -m alarmclock.daemon
Restart=no

[Install]
WantedBy=default.target
"""


def is_installed() -> bool:
    system = platform.system()
    if system == "Darwin":
        return _plist_path().exists()
    if system == "Linux":
        return _systemd_unit_path().exists()
    return False


def install() -> None:
    system = platform.system()
    if system not in ("Darwin", "Linux"):
        raise NotImplementedError(f"Daemon auto-start is not supported on {system}")
    daemon_module.stop()  # avoid a duplicate daemon if one was started manually
    if system == "Darwin":
        path = _plist_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            subprocess.run(["launchctl", "unload", str(path)], check=False)
        path.write_text(_plist_contents())
        subprocess.run(["launchctl", "load", "-w", str(path)], check=True)
    else:
        path = _systemd_unit_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_systemd_unit_contents())
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "--user", "enable", "--now", "alarmclock.service"], check=True)


def uninstall() -> None:
    system = platform.system()
    if system not in ("Darwin", "Linux"):
        raise NotImplementedError(f"Daemon auto-start is not supported on {system}")
    daemon_module.stop()
    if system == "Darwin":
        path = _plist_path()
        if path.exists():
            subprocess.run(["launchctl", "unload", str(path)], check=False)
            path.unlink()
    else:
        path = _systemd_unit_path()
        if path.exists():
            subprocess.run(
                ["systemctl", "--user", "disable", "--now", "alarmclock.service"], check=False
            )
            path.unlink()
            subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
