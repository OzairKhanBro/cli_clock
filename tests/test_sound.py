from unittest.mock import patch

from alarmclock import sound


def test_default_sound_path_returns_string_on_darwin(monkeypatch):
    monkeypatch.setattr(sound.platform, "system", lambda: "Darwin")
    assert sound.default_sound_path() == sound.DEFAULT_SOUND_MAC


def test_default_sound_path_returns_string_on_linux(monkeypatch):
    monkeypatch.setattr(sound.platform, "system", lambda: "Linux")
    assert sound.default_sound_path() == sound.DEFAULT_SOUND_LINUX


def test_default_sound_path_returns_none_on_unknown_platform(monkeypatch):
    monkeypatch.setattr(sound.platform, "system", lambda: "Plan9")
    assert sound.default_sound_path() is None


def test_play_sound_invokes_afplay_on_darwin(monkeypatch, tmp_path):
    fake_sound = tmp_path / "sound.aiff"
    fake_sound.write_text("fake")
    monkeypatch.setattr(sound.platform, "system", lambda: "Darwin")
    with patch.object(sound.subprocess, "run") as mock_run:
        sound.play_sound(str(fake_sound))
    mock_run.assert_called_once_with(["afplay", str(fake_sound)], check=False)


def test_play_sound_invokes_paplay_on_linux(monkeypatch, tmp_path):
    fake_sound = tmp_path / "sound.oga"
    fake_sound.write_text("fake")
    monkeypatch.setattr(sound.platform, "system", lambda: "Linux")
    with patch.object(sound.subprocess, "run") as mock_run:
        sound.play_sound(str(fake_sound))
    mock_run.assert_called_once_with(["paplay", str(fake_sound)], check=False)


def test_play_sound_falls_back_to_bell_when_file_missing(monkeypatch, capsys):
    monkeypatch.setattr(sound.platform, "system", lambda: "Darwin")
    sound.play_sound("/no/such/file.aiff")
    assert capsys.readouterr().out == "\a"
