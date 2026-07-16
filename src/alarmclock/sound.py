from __future__ import annotations

import platform
import subprocess
from pathlib import Path

DEFAULT_SOUND_MAC = "/System/Library/Sounds/Glass.aiff"
DEFAULT_SOUND_LINUX = "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga"


def default_sound_path() -> str | None:
    system = platform.system()
    if system == "Darwin":
        return DEFAULT_SOUND_MAC
    if system == "Linux":
        return DEFAULT_SOUND_LINUX
    return None


def play_sound(path: str | None = None) -> None:
    system = platform.system()
    sound_path = path or default_sound_path()
    if sound_path is None or not Path(sound_path).exists():
        print("\a", end="", flush=True)
        return
    if system == "Darwin":
        subprocess.run(["afplay", sound_path], check=False)
    elif system == "Linux":
        subprocess.run(["paplay", sound_path], check=False)
    else:
        print("\a", end="", flush=True)
