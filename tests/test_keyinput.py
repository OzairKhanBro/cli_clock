import io

from alarmclock.keyinput import read_key_nonblocking


def test_read_key_nonblocking_returns_none_when_stdin_is_not_a_tty(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("x"))
    assert read_key_nonblocking(timeout=0.05) is None
