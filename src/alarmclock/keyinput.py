from __future__ import annotations

import select
import sys
import termios
import tty


def read_key_nonblocking(timeout: float = 0.1) -> str | None:
    """Return a single character if a key is pressed within `timeout` seconds, else None.

    POSIX terminals only (uses termios/tty). Returns None immediately if
    stdin is not an interactive terminal.
    """
    if not sys.stdin.isatty():
        return None
    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        ready, _, _ = select.select([sys.stdin], [], [], timeout)
        if ready:
            return sys.stdin.read(1)
        return None
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
