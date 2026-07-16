# CLI Alarm Clock Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python CLI alarm clock (`alarmclock`) with multiple named/recurring alarms, a detachable background daemon that fires alarms (sound + OS notification) even when no terminal is open and survives reboots, a FIFO ringing queue with snooze, and a live Rich-based TUI dashboard.

**Architecture:** A Typer CLI (`alarmclock`) manages alarms stored as JSON in `~/.config/alarmclock/alarms.json` (file-locked for concurrent access). A detached daemon process polls the alarm store every 15s; every alarm that becomes due is appended to a FIFO ringing queue (`ringing.json`) rather than fought over by a single slot, so simultaneous alarms don't get silently dropped. Only the front (active) entry of the queue actually sounds/notifies; snoozing cedes the active slot to the next entry until its own snooze expires. The daemon self-registers its own PID on startup so it behaves identically whether launched manually (`daemon start`) or by the OS service manager (`daemon install` — launchd on macOS, systemd --user on Linux), which makes it survive logout/reboot. A Rich `Live` dashboard renders the current time, alarm list, and ringing/queue banner, and accepts single-keypress snooze/dismiss input.

**Tech Stack:** Python ≥3.10, Typer (CLI), Rich (TUI/tables/Live), `plyer` (cross-platform OS notifications), `filelock` (safe concurrent JSON access), `pytest` (tests). Sound playback shells out to platform players (`afplay` on macOS, `paplay` on Linux) with a terminal-bell fallback. Auto-start uses `launchctl` (macOS) / `systemctl --user` (Linux). Package management, virtual environment creation, and command execution all go through **uv**.

## Global Constraints

- Target platforms: macOS and Linux (POSIX) only for v1. Windows is out of scope (relies on `termios`/`tty`, `afplay`/`paplay`, POSIX process detachment, launchd/systemd).
- Python version floor: `>=3.10` (needed for `X | None` union syntax used throughout).
- Dependencies limited to: `typer`, `rich`, `plyer`, `filelock` (runtime) and `pytest` (dev). Do not add extra CLI/TUI frameworks — Rich covers all display needs per the chosen stack.
- **Package management uses `uv` exclusively — never invoke `pip` directly.** `uv sync --extra dev` creates/updates `.venv` and installs the project (editable) plus dev dependencies from `pyproject.toml`, producing/updating a committed `uv.lock`. Every test run and CLI invocation in this plan goes through `uv run` (e.g. `uv run pytest ...`, `uv run alarmclock ...`) so it executes inside that managed environment without manual `source .venv/bin/activate`.
- All persistent state lives under `~/.config/alarmclock/` (or `$XDG_CONFIG_HOME/alarmclock/`, or `$ALARMCLOCK_CONFIG_DIR` for tests): `alarms.json`, `ringing.json`, `daemon.pid`, `daemon.log`. Service-manager files live in their OS-standard locations (`~/Library/LaunchAgents/`, `~/.config/systemd/user/`, each overridable via `$ALARMCLOCK_LAUNCHD_DIR`/`$ALARMCLOCK_SYSTEMD_USER_DIR` for tests). No database.
- The daemon polls every `POLL_INTERVAL_SECONDS = 15` while idle and every `RING_INTERVAL_SECONDS = 1` while the ringing queue is non-empty. Ring sound repeats every `RING_REPEAT_SECONDS = 5` for the active entry. Sound playback is blocking (see Task 5) — acceptable given the short default OS sound files.
- **Alarms never fire late** (see `docs/adr/0001-never-fire-missed-alarms-late.md`): if the daemon wasn't running or the machine was asleep through an alarm's exact scheduled minute, that occurrence is skipped, not fired late. Known limitation, not handled with a grace window in v1.
- **Ringing is a FIFO queue, not a single slot**: every alarm that becomes due is enqueued; only the front (active, non-snoozed) entry sounds/notifies at a time. Dismissing or letting a snooze expire promotes the next entry.
- **`once`-recurrence alarms auto-delete** from `alarms.json` the moment their ringing entry is dismissed (via `stop` or the dashboard's `d` key) — never via snooze, since a snoozed alarm hasn't been dismissed yet.
- **Daemon self-registers its own PID** inside `run_forever()` (not the process that launched it), so `daemon status`/`daemon stop` work identically regardless of whether the daemon was started by `daemon start`, `daemon install`'s launchd/systemd entry, or a login-time auto-start (see `docs/adr/0002-daemon-autostart-via-os-service-manager.md`).
- **Accepted risk**: `AlarmStore.get()` followed by a separate `AlarmStore.update()` (e.g. in `enable`/`disable`) is not atomic against a concurrent daemon write to the same alarm. Single-user local tool, millisecond race window, worst case is losing one of two near-simultaneous writes — not worth a compare-and-swap API for v1.
- Package name: `alarmclock`. Console entry point: `alarmclock` (available inside the uv-managed environment after `uv sync`; invoke ad hoc via `uv run alarmclock ...`).
- Source lives under `src/alarmclock/`; tests under `tests/`, using `pytest` via `uv run pytest`.

See `CONTEXT.md` for canonical domain terms (Alarm, Recurrence, Ringing Queue, Active alarm, Snooze) and `docs/adr/` for the two recorded architectural decisions.

---

## File Structure

```
cli_clock/
├── pyproject.toml              # Task 1 — package metadata, deps, entry point
├── uv.lock                     # Task 1 — generated by `uv sync`, committed for reproducibility
├── README.md                   # Task 14 — usage docs
├── CONTEXT.md                  # domain glossary (already written during design review)
├── docs/adr/
│   ├── 0001-never-fire-missed-alarms-late.md
│   └── 0002-daemon-autostart-via-os-service-manager.md
├── src/
│   └── alarmclock/
│       ├── __init__.py         # Task 1
│       ├── paths.py            # Task 1 — config dir + file path resolution
│       ├── models.py           # Task 2 — Alarm dataclass, Recurrence enum, parsing helpers
│       ├── scheduler.py        # Task 3 — pure due/next-fire-time calculations
│       ├── storage.py          # Task 4 — AlarmStore: locked JSON CRUD
│       ├── sound.py            # Task 5 — platform sound playback
│       ├── notify.py           # Task 6 — OS notification wrapper
│       ├── ringing.py          # Task 7 — RingingStore: FIFO ringing/snooze queue
│       ├── daemon.py           # Task 8 — tick() loop + self-registering start/stop/status
│       ├── service.py          # Task 9 — launchd/systemd install/uninstall
│       ├── cli.py              # Tasks 10 & 11 — Typer app and all commands
│       ├── keyinput.py         # Task 12 — non-blocking single keypress reader
│       └── dashboard.py        # Task 13 — Rich Live TUI dashboard
└── tests/
    ├── conftest.py              # Task 1 — shared tmp_path-based fixtures
    ├── test_paths.py            # Task 1
    ├── test_models.py           # Task 2
    ├── test_scheduler.py        # Task 3
    ├── test_storage.py          # Task 4
    ├── test_sound.py            # Task 5
    ├── test_notify.py           # Task 6
    ├── test_ringing.py          # Task 7
    ├── test_daemon.py           # Task 8
    ├── test_service.py          # Task 9
    ├── test_cli.py              # Tasks 10 & 11
    ├── test_keyinput.py         # Task 12
    ├── test_dashboard.py        # Task 13
    └── test_e2e.py              # Task 14
```

## Task Dependency Graph

```
Task 1 (scaffolding)
  ├─► Task 2 (models) ──► Task 3 (scheduler) ─┐
  │                   └─► Task 4 (storage)    ─┤
  ├─► Task 5 (sound)   ─────────────────────── ├─► Task 8 (daemon) ──► Task 9 (service install/uninstall)
  ├─► Task 6 (notify)  ─────────────────────── ┤                                │
  ├─► Task 7 (ringing) ─────────────────────── ┘                                │
  └─► Task 12 (keyinput)                                                        │
        Task 2 + Task 3 + Task 4 ──► Task 10 (CLI alarm mgmt) ──────────────────┼─► Task 11 (CLI daemon/ringing/install cmds) ─┐
        Task 3 + Task 4 + Task 7 + Task 12 ──► Task 13 (dashboard) ─────────────┘                                              ├─► Task 14 (packaging/e2e)
                                                                                                                                 ┘
```

See `TODO.md` for the parallel-execution wave breakdown.

---

### Task 1: Project Scaffolding + Config Paths

**Files:**
- Create: `pyproject.toml`
- Create: `src/alarmclock/__init__.py`
- Create: `src/alarmclock/paths.py`
- Test: `tests/conftest.py`
- Test: `tests/test_paths.py`

**Interfaces:**
- Produces: `alarmclock.paths.get_config_dir() -> Path`, `alarmclock.paths.alarms_file() -> Path`, `alarmclock.paths.ringing_file() -> Path`, `alarmclock.paths.pid_file() -> Path`, `alarmclock.paths.log_file() -> Path` — all later tasks use these to locate persistent state, and all tests use the `isolated_config_dir` fixture from `conftest.py` to avoid touching the real `~/.config`.

- [ ] **Step 1: Create the package skeleton and pyproject.toml**

Create `pyproject.toml`:

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "alarmclock"
version = "0.1.0"
description = "CLI-based alarm clock with a background daemon and live TUI dashboard"
requires-python = ">=3.10"
dependencies = [
    "typer>=0.12",
    "rich>=13.7",
    "plyer>=2.1",
    "filelock>=3.13",
]

[project.optional-dependencies]
dev = ["pytest>=8.0"]

[project.scripts]
alarmclock = "alarmclock.cli:app"

[tool.setuptools.packages.find]
where = ["src"]
```

Create `src/alarmclock/__init__.py`:

```python
"""CLI-based alarm clock."""
```

- [ ] **Step 2: Sync the uv-managed environment with dev dependencies**

Run: `cd /Users/Apple/Documents/repo/assesment/cli_clock && uv sync --extra dev`
Expected: uv creates `.venv/` and `uv.lock` (or updates them if present) and installs `alarmclock` in editable mode plus its dev extras, ending with a summary like `Installed N packages in ...`. (Requires `uv` to already be installed on the machine — see https://docs.astral.sh/uv/getting-started/installation/ if `uv --version` fails.)

- [ ] **Step 3: Write the failing test for config path resolution**

Create `tests/conftest.py`:

```python
import pytest


@pytest.fixture
def isolated_config_dir(tmp_path, monkeypatch):
    """Point ALARMCLOCK_CONFIG_DIR at a throwaway directory for the duration of a test."""
    config_dir = tmp_path / "alarmclock-config"
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(config_dir))
    return config_dir
```

Create `tests/test_paths.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `uv run pytest tests/test_paths.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.paths'`.

- [ ] **Step 5: Implement paths.py**

Create `src/alarmclock/paths.py`:

```python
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
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `uv run pytest tests/test_paths.py -v`
Expected: `4 passed`

- [ ] **Step 7: Commit**

```bash
git init -q 2>/dev/null; git add pyproject.toml uv.lock src/alarmclock/__init__.py src/alarmclock/paths.py tests/conftest.py tests/test_paths.py
git commit -m "feat: scaffold alarmclock package with config path resolution"
```

---

### Task 2: Alarm Model + Recurrence/Time Parsing

**Files:**
- Create: `src/alarmclock/models.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Consumes: nothing beyond the standard library.
- Produces: `Recurrence` enum (`ONCE`, `DAILY`, `WEEKDAYS`, `CUSTOM`) with `str` values `"once"|"daily"|"weekdays"|"custom"`; `Alarm` dataclass with fields `id: str, label: str, hour: int, minute: int, recurrence: Recurrence, days: list[int], enabled: bool, last_fired_date: str | None`; `Alarm.create(label, hour, minute, recurrence, days=None) -> Alarm`; `Alarm.to_dict() -> dict`; `Alarm.from_dict(d: dict) -> Alarm`; `parse_time_spec(spec: str) -> tuple[int, int]`; `parse_recurrence_spec(spec: str) -> tuple[Recurrence, list[int]]`. Tasks 3, 4, 8, 10, 13 all import `Alarm`, `Recurrence`, `parse_time_spec`, `parse_recurrence_spec` from this module.

- [ ] **Step 1: Write failing tests for time and recurrence parsing**

Create `tests/test_models.py`:

```python
import pytest

from alarmclock.models import (
    Alarm,
    Recurrence,
    parse_recurrence_spec,
    parse_time_spec,
)


def test_parse_time_spec_valid():
    assert parse_time_spec("07:30") == (7, 30)
    assert parse_time_spec("23:59") == (23, 59)
    assert parse_time_spec("00:00") == (0, 0)


@pytest.mark.parametrize("spec", ["7-30", "24:00", "07:60", "not-a-time"])
def test_parse_time_spec_invalid_raises(spec):
    with pytest.raises(ValueError):
        parse_time_spec(spec)


def test_parse_recurrence_spec_once():
    assert parse_recurrence_spec("once") == (Recurrence.ONCE, [])


def test_parse_recurrence_spec_daily():
    assert parse_recurrence_spec("daily") == (Recurrence.DAILY, [])


def test_parse_recurrence_spec_weekdays():
    assert parse_recurrence_spec("weekdays") == (Recurrence.WEEKDAYS, [])


def test_parse_recurrence_spec_custom_days():
    recurrence, days = parse_recurrence_spec("mon,wed,fri")
    assert recurrence == Recurrence.CUSTOM
    assert days == [0, 2, 4]


def test_parse_recurrence_spec_unknown_day_raises():
    with pytest.raises(ValueError):
        parse_recurrence_spec("mon,funday")


def test_parse_recurrence_spec_empty_raises():
    with pytest.raises(ValueError):
        parse_recurrence_spec("")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.models'`.

- [ ] **Step 3: Implement parsing helpers and the Recurrence enum**

Create `src/alarmclock/models.py` (parsing + enum section):

```python
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Optional


class Recurrence(str, Enum):
    ONCE = "once"
    DAILY = "daily"
    WEEKDAYS = "weekdays"
    CUSTOM = "custom"


_DAY_ABBREV = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def parse_time_spec(spec: str) -> tuple[int, int]:
    parts = spec.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid time '{spec}', expected HH:MM")
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise ValueError(f"Invalid time '{spec}', expected HH:MM") from exc
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Invalid time '{spec}', hour must be 0-23 and minute 0-59")
    return hour, minute


def parse_recurrence_spec(spec: str) -> tuple[Recurrence, list[int]]:
    spec = spec.strip().lower()
    if spec == "once":
        return Recurrence.ONCE, []
    if spec == "daily":
        return Recurrence.DAILY, []
    if spec == "weekdays":
        return Recurrence.WEEKDAYS, []
    days: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if part not in _DAY_ABBREV:
            raise ValueError(
                f"Unknown recurrence '{spec}'. Use once|daily|weekdays or "
                "comma-separated days (mon,tue,wed,thu,fri,sat,sun)"
            )
        days.append(_DAY_ABBREV[part])
    if not days:
        raise ValueError(f"Unknown recurrence '{spec}'")
    return Recurrence.CUSTOM, sorted(set(days))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_models.py -v`
Expected: `9 passed`

- [ ] **Step 5: Write failing tests for the Alarm dataclass**

Append to `tests/test_models.py`:

```python
def test_alarm_create_generates_id_and_defaults():
    alarm = Alarm.create(label="Wake up", hour=7, minute=30, recurrence=Recurrence.DAILY)
    assert alarm.label == "Wake up"
    assert alarm.hour == 7
    assert alarm.minute == 30
    assert alarm.recurrence == Recurrence.DAILY
    assert alarm.enabled is True
    assert alarm.days == []
    assert alarm.last_fired_date is None
    assert isinstance(alarm.id, str) and len(alarm.id) > 0


def test_alarm_create_rejects_invalid_hour_or_minute():
    with pytest.raises(ValueError):
        Alarm.create(label="x", hour=24, minute=0, recurrence=Recurrence.ONCE)
    with pytest.raises(ValueError):
        Alarm.create(label="x", hour=0, minute=60, recurrence=Recurrence.ONCE)


def test_alarm_round_trips_through_dict():
    original = Alarm.create(
        label="Gym", hour=6, minute=15, recurrence=Recurrence.CUSTOM, days=[0, 2, 4]
    )
    restored = Alarm.from_dict(original.to_dict())
    assert restored == original


def test_alarm_to_dict_serializes_recurrence_as_plain_string():
    alarm = Alarm.create(label="Gym", hour=6, minute=15, recurrence=Recurrence.WEEKDAYS)
    assert alarm.to_dict()["recurrence"] == "weekdays"
```

- [ ] **Step 6: Run tests to verify they fail**

Run: `uv run pytest tests/test_models.py -v -k alarm`
Expected: FAIL with `NameError: name 'Alarm' is not defined`.

- [ ] **Step 7: Implement the Alarm dataclass**

Append to `src/alarmclock/models.py`:

```python
@dataclass
class Alarm:
    id: str
    label: str
    hour: int
    minute: int
    recurrence: Recurrence
    days: list[int] = field(default_factory=list)
    enabled: bool = True
    last_fired_date: Optional[str] = None

    @staticmethod
    def create(
        label: str,
        hour: int,
        minute: int,
        recurrence: Recurrence,
        days: list[int] | None = None,
    ) -> "Alarm":
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError(f"Invalid alarm time {hour:02d}:{minute:02d}")
        return Alarm(
            id=uuid.uuid4().hex[:8],
            label=label,
            hour=hour,
            minute=minute,
            recurrence=recurrence,
            days=sorted(set(days)) if days else [],
        )

    def to_dict(self) -> dict:
        data = asdict(self)
        data["recurrence"] = self.recurrence.value
        return data

    @staticmethod
    def from_dict(data: dict) -> "Alarm":
        return Alarm(
            id=data["id"],
            label=data["label"],
            hour=data["hour"],
            minute=data["minute"],
            recurrence=Recurrence(data["recurrence"]),
            days=list(data.get("days", [])),
            enabled=data.get("enabled", True),
            last_fired_date=data.get("last_fired_date"),
        )
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `uv run pytest tests/test_models.py -v`
Expected: `13 passed`

- [ ] **Step 9: Commit**

```bash
git add src/alarmclock/models.py tests/test_models.py
git commit -m "feat: add Alarm model and time/recurrence parsing"
```

---

### Task 3: Scheduler (Pure Due/Next-Fire Calculations)

**Files:**
- Create: `src/alarmclock/scheduler.py`
- Test: `tests/test_scheduler.py`

**Interfaces:**
- Consumes: `alarmclock.models.Alarm`, `alarmclock.models.Recurrence` (Task 2).
- Produces: `next_fire_time(alarm: Alarm, now: datetime) -> datetime | None`, `is_due(alarm: Alarm, now: datetime) -> bool`. Tasks 8 (daemon tick) and 13 (dashboard) call both functions. Per the "never fire late" ADR, both intentionally treat a passed target minute as "roll to the next occurrence," not "fire now."

- [ ] **Step 1: Write failing tests for next_fire_time and is_due**

Create `tests/test_scheduler.py`:

```python
from datetime import datetime

from alarmclock.models import Alarm, Recurrence
from alarmclock.scheduler import is_due, next_fire_time


def test_next_fire_time_today_if_not_yet_passed():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    now = datetime(2026, 7, 16, 8, 0)  # Thursday
    assert next_fire_time(alarm, now) == datetime(2026, 7, 16, 9, 0)


def test_next_fire_time_tomorrow_if_today_passed():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    now = datetime(2026, 7, 16, 10, 0)  # Thursday, past 9am
    assert next_fire_time(alarm, now) == datetime(2026, 7, 17, 9, 0)


def test_next_fire_time_disabled_returns_none():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    alarm.enabled = False
    now = datetime(2026, 7, 16, 8, 0)
    assert next_fire_time(alarm, now) is None


def test_next_fire_time_once_already_fired_returns_none():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.ONCE)
    alarm.last_fired_date = "2026-07-16"
    now = datetime(2026, 7, 16, 8, 0)
    assert next_fire_time(alarm, now) is None


def test_next_fire_time_weekdays_skips_weekend():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.WEEKDAYS)
    now = datetime(2026, 7, 17, 10, 0)  # Friday, past 9am
    assert next_fire_time(alarm, now) == datetime(2026, 7, 20, 9, 0)


def test_next_fire_time_custom_days_picks_matching_weekday():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.CUSTOM, days=[1, 3])
    now = datetime(2026, 7, 16, 8, 0)  # Thursday
    assert next_fire_time(alarm, now) == datetime(2026, 7, 16, 9, 0)


def test_next_fire_time_skips_day_already_fired_today():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    alarm.last_fired_date = "2026-07-16"
    now = datetime(2026, 7, 16, 9, 0)
    assert next_fire_time(alarm, now) == datetime(2026, 7, 17, 9, 0)


def test_is_due_true_at_exact_minute():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    now = datetime(2026, 7, 16, 9, 0, 42)
    assert is_due(alarm, now) is True


def test_is_due_false_before_target_minute():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    now = datetime(2026, 7, 16, 8, 59)
    assert is_due(alarm, now) is False


def test_is_due_false_when_disabled():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    alarm.enabled = False
    now = datetime(2026, 7, 16, 9, 0)
    assert is_due(alarm, now) is False


def test_is_due_false_if_already_fired_today():
    alarm = Alarm.create(label="x", hour=9, minute=0, recurrence=Recurrence.DAILY)
    alarm.last_fired_date = "2026-07-16"
    now = datetime(2026, 7, 16, 9, 0)
    assert is_due(alarm, now) is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_scheduler.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.scheduler'`.

- [ ] **Step 3: Implement scheduler.py**

Create `src/alarmclock/scheduler.py`:

```python
from __future__ import annotations

from datetime import datetime, timedelta

from alarmclock.models import Alarm, Recurrence

_LOOKAHEAD_DAYS = 8


def _allowed_weekdays(alarm: Alarm) -> set[int] | None:
    if alarm.recurrence == Recurrence.WEEKDAYS:
        return {0, 1, 2, 3, 4}
    if alarm.recurrence == Recurrence.CUSTOM:
        return set(alarm.days)
    return None


def next_fire_time(alarm: Alarm, now: datetime) -> datetime | None:
    if not alarm.enabled:
        return None
    if alarm.recurrence == Recurrence.ONCE and alarm.last_fired_date is not None:
        return None

    allowed = _allowed_weekdays(alarm)
    now_minute = now.replace(second=0, microsecond=0)

    for offset in range(_LOOKAHEAD_DAYS):
        day = now.date() + timedelta(days=offset)
        if allowed is not None and day.weekday() not in allowed:
            continue
        if alarm.last_fired_date == day.isoformat():
            continue
        candidate = datetime(day.year, day.month, day.day, alarm.hour, alarm.minute)
        if candidate < now_minute:
            continue
        return candidate
    return None


def is_due(alarm: Alarm, now: datetime) -> bool:
    fire_time = next_fire_time(alarm, now)
    if fire_time is None:
        return False
    return fire_time == now.replace(second=0, microsecond=0)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_scheduler.py -v`
Expected: `11 passed`

- [ ] **Step 5: Commit**

```bash
git add src/alarmclock/scheduler.py tests/test_scheduler.py
git commit -m "feat: add pure scheduler functions for alarm due/next-fire calculations"
```

---

### Task 4: AlarmStore (Locked JSON Persistence)

**Files:**
- Create: `src/alarmclock/storage.py`
- Test: `tests/test_storage.py`

**Interfaces:**
- Consumes: `alarmclock.models.Alarm` (Task 2).
- Produces: `AlarmStore(path: Path)` with methods `list_alarms() -> list[Alarm]`, `add(alarm: Alarm) -> Alarm`, `remove(alarm_id: str) -> bool`, `update(alarm: Alarm) -> bool`, `get(alarm_id: str) -> Alarm | None`. Tasks 8, 10, 11, 13 all construct `AlarmStore(paths.alarms_file())` and call these methods. Per Global Constraints, get()-then-update() races against a concurrent writer are an accepted risk — no compare-and-swap API.

- [ ] **Step 1: Write failing tests for AlarmStore CRUD**

Create `tests/test_storage.py`:

```python
from alarmclock.models import Alarm, Recurrence
from alarmclock.storage import AlarmStore


def _make_alarm(label="Wake up"):
    return Alarm.create(label=label, hour=7, minute=0, recurrence=Recurrence.DAILY)


def test_list_alarms_empty_when_file_missing(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    assert store.list_alarms() == []


def test_add_then_list_returns_alarm(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    alarm = _make_alarm()
    store.add(alarm)
    assert store.list_alarms() == [alarm]


def test_add_persists_across_store_instances(tmp_path):
    path = tmp_path / "alarms.json"
    AlarmStore(path).add(_make_alarm())
    assert len(AlarmStore(path).list_alarms()) == 1


def test_get_returns_matching_alarm(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    alarm = _make_alarm()
    store.add(alarm)
    assert store.get(alarm.id) == alarm


def test_get_returns_none_when_missing(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    assert store.get("does-not-exist") is None


def test_remove_deletes_alarm_and_returns_true(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    alarm = _make_alarm()
    store.add(alarm)
    assert store.remove(alarm.id) is True
    assert store.list_alarms() == []


def test_remove_returns_false_when_missing(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    assert store.remove("does-not-exist") is False


def test_update_persists_changes(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    alarm = _make_alarm()
    store.add(alarm)
    alarm.enabled = False
    assert store.update(alarm) is True
    assert store.get(alarm.id).enabled is False


def test_update_returns_false_when_missing(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    assert store.update(_make_alarm()) is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_storage.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.storage'`.

- [ ] **Step 3: Implement storage.py**

Create `src/alarmclock/storage.py`:

```python
from __future__ import annotations

import json
from pathlib import Path

from filelock import FileLock

from alarmclock.models import Alarm


class AlarmStore:
    def __init__(self, path: Path):
        self.path = path
        self.lock_path = path.with_suffix(path.suffix + ".lock")

    def _read_raw(self) -> list[dict]:
        if not self.path.exists():
            return []
        text = self.path.read_text().strip()
        if not text:
            return []
        return json.loads(text)

    def _write_raw(self, items: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(items, indent=2))

    def list_alarms(self) -> list[Alarm]:
        with FileLock(str(self.lock_path)):
            return [Alarm.from_dict(d) for d in self._read_raw()]

    def add(self, alarm: Alarm) -> Alarm:
        with FileLock(str(self.lock_path)):
            items = self._read_raw()
            items.append(alarm.to_dict())
            self._write_raw(items)
        return alarm

    def remove(self, alarm_id: str) -> bool:
        with FileLock(str(self.lock_path)):
            items = self._read_raw()
            filtered = [d for d in items if d["id"] != alarm_id]
            removed = len(filtered) != len(items)
            if removed:
                self._write_raw(filtered)
        return removed

    def update(self, alarm: Alarm) -> bool:
        with FileLock(str(self.lock_path)):
            items = self._read_raw()
            for index, d in enumerate(items):
                if d["id"] == alarm.id:
                    items[index] = alarm.to_dict()
                    self._write_raw(items)
                    return True
        return False

    def get(self, alarm_id: str) -> Alarm | None:
        for alarm in self.list_alarms():
            if alarm.id == alarm_id:
                return alarm
        return None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_storage.py -v`
Expected: `9 passed`

- [ ] **Step 5: Commit**

```bash
git add src/alarmclock/storage.py tests/test_storage.py
git commit -m "feat: add file-locked JSON AlarmStore"
```

---

### Task 5: Sound Playback

**Files:**
- Create: `src/alarmclock/sound.py`
- Test: `tests/test_sound.py`

**Interfaces:**
- Consumes: nothing beyond the standard library.
- Produces: `default_sound_path() -> str | None`, `play_sound(path: str | None = None) -> None`. Task 8 (daemon tick) calls `play_sound()`. Playback is intentionally blocking (Global Constraints) — kept simple since default OS sounds are short.

- [ ] **Step 1: Write failing tests for sound dispatch**

Create `tests/test_sound.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_sound.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.sound'`.

- [ ] **Step 3: Implement sound.py**

Create `src/alarmclock/sound.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_sound.py -v`
Expected: `6 passed`

- [ ] **Step 5: Commit**

```bash
git add src/alarmclock/sound.py tests/test_sound.py
git commit -m "feat: add platform sound playback for alarm ringing"
```

---

### Task 6: OS Notification Wrapper

**Files:**
- Create: `src/alarmclock/notify.py`
- Test: `tests/test_notify.py`

**Interfaces:**
- Consumes: `plyer.notification` (third-party).
- Produces: `send_notification(title: str, message: str) -> None`. Task 8 (daemon tick) calls this when an alarm fires or a snooze ends.

- [ ] **Step 1: Write failing tests for notification wrapper**

Create `tests/test_notify.py`:

```python
from unittest.mock import patch

from alarmclock import notify


def test_send_notification_calls_plyer_notify():
    with patch.object(notify._plyer_notification, "notify") as mock_notify:
        notify.send_notification("Alarm", "Wake up")
    mock_notify.assert_called_once_with(title="Alarm", message="Wake up", timeout=10)


def test_send_notification_falls_back_on_plyer_failure(capsys):
    with patch.object(notify._plyer_notification, "notify", side_effect=RuntimeError("no backend")):
        notify.send_notification("Alarm", "Wake up")
    assert "[notification] Alarm: Wake up" in capsys.readouterr().out
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_notify.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.notify'`.

- [ ] **Step 3: Implement notify.py**

Create `src/alarmclock/notify.py`:

```python
from plyer import notification as _plyer_notification


def send_notification(title: str, message: str) -> None:
    try:
        _plyer_notification.notify(title=title, message=message, timeout=10)
    except Exception:
        print(f"[notification] {title}: {message}")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_notify.py -v`
Expected: `2 passed`

- [ ] **Step 5: Commit**

```bash
git add src/alarmclock/notify.py tests/test_notify.py
git commit -m "feat: add OS notification wrapper around plyer"
```

---

### Task 7: RingingStore (FIFO Ringing/Snooze Queue)

**Files:**
- Create: `src/alarmclock/ringing.py`
- Test: `tests/test_ringing.py`

**Interfaces:**
- Consumes: nothing beyond the standard library.
- Produces: `RingingEntry` dataclass (`alarm_id: str, started_at: str, snoozed_until: str | None`); `RingingStore(path: Path)` with methods `list_all() -> list[RingingEntry]`, `get_active() -> RingingEntry | None` (first entry with `snoozed_until is None`), `enqueue(alarm_id: str, now: datetime) -> RingingEntry` (append to back), `dismiss_active() -> RingingEntry | None` (remove the active entry), `snooze_active(minutes: int, now: datetime) -> RingingEntry | None` (set `snoozed_until` on the active entry, ceding the slot), `promote_expired_snoozes(now: datetime) -> list[str]` (clear `snoozed_until` on any entry past its snooze time, return their alarm ids), `clear_all() -> None`. Tasks 8, 9, 11, 13 all construct `RingingStore(paths.ringing_file())` and call these methods. Matches the "Ringing Queue"/"Active alarm"/"Snooze" terms in `CONTEXT.md`.

- [ ] **Step 1: Write failing tests for the ringing queue**

Create `tests/test_ringing.py`:

```python
from datetime import datetime, timedelta

from alarmclock.ringing import RingingStore


def test_get_active_returns_none_when_queue_empty(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    assert store.get_active() is None


def test_enqueue_then_get_active_returns_entry(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    entry = store.enqueue("abc123", now)
    assert entry.alarm_id == "abc123"
    assert entry.started_at == now.isoformat()
    assert entry.snoozed_until is None
    assert store.get_active() == entry


def test_second_enqueue_stays_queued_behind_first(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    first = store.enqueue("abc123", now)
    store.enqueue("def456", now)
    assert store.get_active() == first
    assert [e.alarm_id for e in store.list_all()] == ["abc123", "def456"]


def test_dismiss_active_removes_front_entry_and_promotes_next(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    store.enqueue("abc123", now)
    store.enqueue("def456", now)
    dismissed = store.dismiss_active()
    assert dismissed.alarm_id == "abc123"
    assert store.get_active().alarm_id == "def456"


def test_dismiss_active_returns_none_when_queue_empty(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    assert store.dismiss_active() is None


def test_snooze_active_sets_snoozed_until_and_cedes_active_slot(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    store.enqueue("abc123", now)
    store.enqueue("def456", now)
    snoozed = store.snooze_active(9, now)
    assert snoozed.alarm_id == "abc123"
    assert snoozed.snoozed_until == (now + timedelta(minutes=9)).isoformat()
    assert store.get_active().alarm_id == "def456"


def test_snooze_active_returns_none_when_queue_empty(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    assert store.snooze_active(9, datetime(2026, 7, 16, 7, 0)) is None


def test_promote_expired_snoozes_clears_snooze_and_returns_ids(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    store.enqueue("abc123", now)
    store.snooze_active(9, now)
    later = now + timedelta(minutes=10)
    promoted = store.promote_expired_snoozes(later)
    assert promoted == ["abc123"]
    entry = store.get_active()
    assert entry.alarm_id == "abc123"
    assert entry.snoozed_until is None
    assert entry.started_at == later.isoformat()


def test_promote_expired_snoozes_leaves_future_snoozes_untouched(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    now = datetime(2026, 7, 16, 7, 0)
    store.enqueue("abc123", now)
    store.snooze_active(9, now)
    promoted = store.promote_expired_snoozes(now + timedelta(minutes=1))
    assert promoted == []
    assert store.get_active() is None


def test_clear_all_empties_queue(tmp_path):
    store = RingingStore(tmp_path / "ringing.json")
    store.enqueue("abc123", datetime(2026, 7, 16, 7, 0))
    store.clear_all()
    assert store.list_all() == []
    assert store.get_active() is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_ringing.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.ringing'`.

- [ ] **Step 3: Implement ringing.py**

Create `src/alarmclock/ringing.py`:

```python
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional


@dataclass
class RingingEntry:
    alarm_id: str
    started_at: str
    snoozed_until: Optional[str] = None


class RingingStore:
    def __init__(self, path: Path):
        self.path = path

    def _read_all(self) -> list[RingingEntry]:
        if not self.path.exists():
            return []
        text = self.path.read_text().strip()
        if not text:
            return []
        return [RingingEntry(**d) for d in json.loads(text)]

    def _write_all(self, entries: list[RingingEntry]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([asdict(e) for e in entries]))

    def list_all(self) -> list[RingingEntry]:
        return self._read_all()

    def get_active(self) -> RingingEntry | None:
        for entry in self._read_all():
            if entry.snoozed_until is None:
                return entry
        return None

    def enqueue(self, alarm_id: str, now: datetime) -> RingingEntry:
        entries = self._read_all()
        entry = RingingEntry(alarm_id=alarm_id, started_at=now.isoformat())
        entries.append(entry)
        self._write_all(entries)
        return entry

    def dismiss_active(self) -> RingingEntry | None:
        entries = self._read_all()
        for index, entry in enumerate(entries):
            if entry.snoozed_until is None:
                removed = entries.pop(index)
                self._write_all(entries)
                return removed
        return None

    def snooze_active(self, minutes: int, now: datetime) -> RingingEntry | None:
        entries = self._read_all()
        for entry in entries:
            if entry.snoozed_until is None:
                entry.snoozed_until = (now + timedelta(minutes=minutes)).isoformat()
                self._write_all(entries)
                return entry
        return None

    def promote_expired_snoozes(self, now: datetime) -> list[str]:
        entries = self._read_all()
        promoted_ids = []
        changed = False
        for entry in entries:
            if entry.snoozed_until is not None and now >= datetime.fromisoformat(entry.snoozed_until):
                entry.snoozed_until = None
                entry.started_at = now.isoformat()
                promoted_ids.append(entry.alarm_id)
                changed = True
        if changed:
            self._write_all(entries)
        return promoted_ids

    def clear_all(self) -> None:
        self._write_all([])
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_ringing.py -v`
Expected: `10 passed`

- [ ] **Step 5: Commit**

```bash
git add src/alarmclock/ringing.py tests/test_ringing.py
git commit -m "feat: add FIFO RingingStore queue for ringing/snooze state"
```

---

### Task 8: Daemon (Tick Loop + Self-Registering Lifecycle)

**Files:**
- Create: `src/alarmclock/daemon.py`
- Test: `tests/test_daemon.py`

**Interfaces:**
- Consumes: `AlarmStore` (Task 4), `RingingStore` (Task 7), `is_due` (Task 3), `play_sound` (Task 5), `send_notification` (Task 6), path helpers (Task 1).
- Produces: `tick(store, ringing, now, last_ring_sound, monotonic_now) -> float`; `run_forever() -> None`; `start() -> int`; `stop() -> bool`; `status() -> int | None`. Task 9 (service install) calls `stop()` before installing. Task 11 (CLI) calls `start`/`stop`/`status`. Every alarm found due is enqueued (not gated behind "nothing else ringing"), so simultaneous alarms all get queued instead of dropped. `run_forever()` writes its own PID to `paths.pid_file()` on startup regardless of how it was launched (manual `start()` or an OS service), so `status()`/`stop()` work uniformly either way.

- [ ] **Step 1: Write failing tests for `tick()`**

Create `tests/test_daemon.py`:

```python
import time
from datetime import datetime
from unittest.mock import patch

from alarmclock.daemon import RING_REPEAT_SECONDS, start, status, stop, tick
from alarmclock.models import Alarm, Recurrence
from alarmclock.ringing import RingingStore
from alarmclock.storage import AlarmStore


def _store(tmp_path):
    return AlarmStore(tmp_path / "alarms.json")


def _ringing(tmp_path):
    return RingingStore(tmp_path / "ringing.json")


def test_tick_enqueues_due_alarm_and_rings_it(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    alarm = Alarm.create(label="Wake up", hour=7, minute=0, recurrence=Recurrence.DAILY)
    store.add(alarm)
    now = datetime(2026, 7, 16, 7, 0)

    with patch("alarmclock.daemon.play_sound") as mock_sound, \
         patch("alarmclock.daemon.send_notification") as mock_notify:
        tick(store, ringing, now, last_ring_sound=0.0, monotonic_now=100.0)

    mock_sound.assert_called_once()
    mock_notify.assert_called_once_with("Alarm", "Wake up")
    assert ringing.get_active().alarm_id == alarm.id
    assert store.get(alarm.id).last_fired_date == "2026-07-16"


def test_tick_does_nothing_when_no_alarm_due(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    store.add(Alarm.create(label="Wake up", hour=7, minute=0, recurrence=Recurrence.DAILY))
    now = datetime(2026, 7, 16, 8, 0)

    with patch("alarmclock.daemon.play_sound") as mock_sound:
        tick(store, ringing, now, last_ring_sound=0.0, monotonic_now=100.0)

    mock_sound.assert_not_called()
    assert ringing.get_active() is None


def test_tick_queues_second_alarm_due_while_first_is_ringing(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    first = Alarm.create(label="Wake up", hour=7, minute=0, recurrence=Recurrence.DAILY)
    second = Alarm.create(label="Standup", hour=7, minute=0, recurrence=Recurrence.DAILY)
    store.add(first)
    store.add(second)
    now = datetime(2026, 7, 16, 7, 0)

    with patch("alarmclock.daemon.play_sound"), patch("alarmclock.daemon.send_notification"):
        tick(store, ringing, now, last_ring_sound=0.0, monotonic_now=100.0)

    ids = sorted(e.alarm_id for e in ringing.list_all())
    assert ids == sorted([first.id, second.id])
    assert ringing.get_active().alarm_id in (first.id, second.id)


def test_tick_promotes_next_queued_alarm_after_active_is_dismissed(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))
    ringing.enqueue("def456", datetime(2026, 7, 16, 7, 0))
    ringing.dismiss_active()

    with patch("alarmclock.daemon.play_sound") as mock_sound:
        tick(store, ringing, datetime(2026, 7, 16, 7, 1), last_ring_sound=0.0, monotonic_now=100.0)

    assert ringing.get_active().alarm_id == "def456"
    mock_sound.assert_called_once()


def test_tick_repeats_sound_while_ringing_after_interval_elapses(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))

    with patch("alarmclock.daemon.play_sound") as mock_sound:
        result = tick(
            store,
            ringing,
            datetime(2026, 7, 16, 7, 1),
            last_ring_sound=0.0,
            monotonic_now=RING_REPEAT_SECONDS + 1,
        )

    mock_sound.assert_called_once()
    assert result == RING_REPEAT_SECONDS + 1


def test_tick_does_not_repeat_sound_before_interval_elapses(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))

    with patch("alarmclock.daemon.play_sound") as mock_sound:
        result = tick(
            store, ringing, datetime(2026, 7, 16, 7, 1), last_ring_sound=100.0, monotonic_now=101.0
        )

    mock_sound.assert_not_called()
    assert result == 100.0


def test_tick_resumes_ringing_when_snooze_expires(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    now = datetime(2026, 7, 16, 7, 0)
    ringing.enqueue("abc123", now)
    ringing.snooze_active(9, now)

    with patch("alarmclock.daemon.play_sound") as mock_sound, \
         patch("alarmclock.daemon.send_notification") as mock_notify:
        tick(
            store, ringing, datetime(2026, 7, 16, 7, 9, 1), last_ring_sound=0.0, monotonic_now=500.0
        )

    mock_sound.assert_called_once()
    mock_notify.assert_called_once_with("Alarm", "Snooze ended")
    assert ringing.get_active().snoozed_until is None


def test_tick_stays_quiet_while_snooze_has_not_expired(tmp_path):
    store = _store(tmp_path)
    ringing = _ringing(tmp_path)
    now = datetime(2026, 7, 16, 7, 0)
    ringing.enqueue("abc123", now)
    ringing.snooze_active(9, now)

    with patch("alarmclock.daemon.play_sound") as mock_sound:
        tick(store, ringing, datetime(2026, 7, 16, 7, 5), last_ring_sound=0.0, monotonic_now=500.0)

    mock_sound.assert_not_called()


def test_status_returns_none_when_no_pid_file(isolated_config_dir):
    assert status() is None


def test_start_stop_status_lifecycle(isolated_config_dir):
    pid = start()
    try:
        assert isinstance(pid, int)
        deadline = time.monotonic() + 3
        while status() != pid and time.monotonic() < deadline:
            time.sleep(0.1)
        assert status() == pid
    finally:
        assert stop() is True
        assert status() is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_daemon.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.daemon'`.

- [ ] **Step 3: Implement daemon.py**

Create `src/alarmclock/daemon.py`:

```python
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from datetime import datetime

from alarmclock.notify import send_notification
from alarmclock.paths import alarms_file, log_file, pid_file, ringing_file
from alarmclock.ringing import RingingStore
from alarmclock.scheduler import is_due
from alarmclock.sound import play_sound
from alarmclock.storage import AlarmStore

POLL_INTERVAL_SECONDS = 15
RING_INTERVAL_SECONDS = 1
RING_REPEAT_SECONDS = 5


def tick(
    store: AlarmStore,
    ringing: RingingStore,
    now: datetime,
    last_ring_sound: float,
    monotonic_now: float,
) -> float:
    """Run one daemon check. Returns the updated last_ring_sound monotonic timestamp."""
    newly_fired_labels: dict[str, str] = {}
    for alarm in store.list_alarms():
        if is_due(alarm, now):
            alarm.last_fired_date = now.date().isoformat()
            store.update(alarm)
            ringing.enqueue(alarm.id, now)
            newly_fired_labels[alarm.id] = alarm.label

    just_promoted = ringing.promote_expired_snoozes(now)

    active = ringing.get_active()
    if active is None:
        return last_ring_sound

    if active.alarm_id in newly_fired_labels:
        send_notification("Alarm", newly_fired_labels[active.alarm_id] or "Time's up!")
        play_sound()
        return monotonic_now

    if active.alarm_id in just_promoted:
        send_notification("Alarm", "Snooze ended")
        play_sound()
        return monotonic_now

    if monotonic_now - last_ring_sound >= RING_REPEAT_SECONDS:
        play_sound()
        return monotonic_now
    return last_ring_sound


def run_forever() -> None:
    pid_file().write_text(str(os.getpid()))
    store = AlarmStore(alarms_file())
    ringing = RingingStore(ringing_file())
    running = {"value": True}

    def handle_term(signum, frame):
        running["value"] = False

    signal.signal(signal.SIGTERM, handle_term)

    try:
        last_ring_sound = 0.0
        while running["value"]:
            now = datetime.now()
            last_ring_sound = tick(store, ringing, now, last_ring_sound, time.monotonic())
            sleep_for = (
                RING_INTERVAL_SECONDS if ringing.get_active() is not None else POLL_INTERVAL_SECONDS
            )
            time.sleep(sleep_for)
    finally:
        if pid_file().exists() and pid_file().read_text().strip() == str(os.getpid()):
            pid_file().unlink()


def start() -> int:
    if status() is not None:
        raise RuntimeError("Daemon is already running")
    log = open(log_file(), "a")
    proc = subprocess.Popen(
        [sys.executable, "-m", "alarmclock.daemon"],
        stdout=log,
        stderr=log,
        start_new_session=True,
    )
    return proc.pid


def stop() -> bool:
    pid = status()
    if pid is None:
        return False
    os.kill(pid, signal.SIGTERM)
    pid_file().unlink(missing_ok=True)
    return True


def status() -> int | None:
    if not pid_file().exists():
        return None
    try:
        pid = int(pid_file().read_text().strip())
    except ValueError:
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        pid_file().unlink(missing_ok=True)
        return None
    return pid


if __name__ == "__main__":
    run_forever()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_daemon.py -v`
Expected: `10 passed`. Note: `test_start_stop_status_lifecycle` spawns a real subprocess and takes ~1-2s.

- [ ] **Step 5: Commit**

```bash
git add src/alarmclock/daemon.py tests/test_daemon.py
git commit -m "feat: add daemon tick loop with ringing queue and self-registering PID lifecycle"
```

---

### Task 9: OS Service Integration (launchd/systemd Auto-Start)

**Files:**
- Create: `src/alarmclock/service.py`
- Test: `tests/test_service.py`

**Interfaces:**
- Consumes: `alarmclock.daemon.stop` (Task 8).
- Produces: `is_installed() -> bool`, `install() -> None`, `uninstall() -> None`. Task 11 (CLI) wraps these as `daemon install`/`daemon uninstall`. Per the autostart ADR, `install()` stops any existing tracked daemon first (so the service-managed process is the only instance) then writes and enables the platform unit; `uninstall()` disables the unit, removes it, and stops the daemon.

- [ ] **Step 1: Write failing tests for service install/uninstall**

Create `tests/test_service.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_service.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.service'`.

- [ ] **Step 3: Implement service.py**

Create `src/alarmclock/service.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_service.py -v`
Expected: `6 passed`

- [ ] **Step 5: Commit**

```bash
git add src/alarmclock/service.py tests/test_service.py
git commit -m "feat: add launchd/systemd daemon auto-start install/uninstall"
```

---

### Task 10: CLI — Alarm Management Commands

**Files:**
- Create: `src/alarmclock/cli.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `Alarm`, `parse_time_spec`, `parse_recurrence_spec` (Task 2), `AlarmStore` (Task 4), path helpers (Task 1).
- Produces: `app = typer.Typer()` with commands `add`, `list`, `remove`, `enable`, `disable`. Task 11 extends this same `app` with daemon/ringing/install commands and Task 13 adds `dashboard`; both must be merged into this file, not overwrite it.

- [ ] **Step 1: Write failing tests for alarm management commands**

Create `tests/test_cli.py`:

```python
from typer.testing import CliRunner

from alarmclock.cli import app
from alarmclock.storage import AlarmStore

runner = CliRunner()


def test_add_creates_alarm(isolated_config_dir):
    result = runner.invoke(app, ["add", "07:30", "--label", "Wake up", "--repeat", "daily"])
    assert result.exit_code == 0
    assert "Added alarm" in result.stdout
    from alarmclock.paths import alarms_file

    alarms = AlarmStore(alarms_file()).list_alarms()
    assert len(alarms) == 1
    assert alarms[0].label == "Wake up"


def test_add_rejects_invalid_time(isolated_config_dir):
    result = runner.invoke(app, ["add", "25:00", "--label", "Bad"])
    assert result.exit_code != 0


def test_list_shows_added_alarms(isolated_config_dir):
    runner.invoke(app, ["add", "07:30", "--label", "Wake up", "--repeat", "daily"])
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    assert "Wake up" in result.stdout
    assert "07:30" in result.stdout


def test_remove_deletes_alarm(isolated_config_dir):
    runner.invoke(app, ["add", "07:30", "--label", "Wake up"])
    from alarmclock.paths import alarms_file

    alarm_id = AlarmStore(alarms_file()).list_alarms()[0].id
    result = runner.invoke(app, ["remove", alarm_id])
    assert result.exit_code == 0
    assert AlarmStore(alarms_file()).list_alarms() == []


def test_remove_unknown_id_fails(isolated_config_dir):
    result = runner.invoke(app, ["remove", "does-not-exist"])
    assert result.exit_code != 0


def test_disable_then_enable_alarm(isolated_config_dir):
    runner.invoke(app, ["add", "07:30", "--label", "Wake up"])
    from alarmclock.paths import alarms_file

    store = AlarmStore(alarms_file())
    alarm_id = store.list_alarms()[0].id

    runner.invoke(app, ["disable", alarm_id])
    assert store.get(alarm_id).enabled is False

    runner.invoke(app, ["enable", alarm_id])
    assert store.get(alarm_id).enabled is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_cli.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.cli'`.

- [ ] **Step 3: Implement cli.py (alarm management commands)**

Create `src/alarmclock/cli.py`:

```python
from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from alarmclock.models import Alarm, parse_recurrence_spec, parse_time_spec
from alarmclock.paths import alarms_file
from alarmclock.storage import AlarmStore

app = typer.Typer(help="CLI-based alarm clock")
console = Console()


def _store() -> AlarmStore:
    return AlarmStore(alarms_file())


@app.command()
def add(
    time: str = typer.Argument(..., help="Alarm time as HH:MM (24h)"),
    label: str = typer.Option("", "--label", "-l", help="Alarm label"),
    repeat: str = typer.Option(
        "once", "--repeat", "-r", help="once|daily|weekdays|mon,tue,wed,..."
    ),
) -> None:
    try:
        hour, minute = parse_time_spec(time)
        recurrence, days = parse_recurrence_spec(repeat)
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1)

    alarm = Alarm.create(label=label, hour=hour, minute=minute, recurrence=recurrence, days=days)
    _store().add(alarm)
    console.print(
        f"[green]Added alarm[/green] {alarm.id}: {label or '(no label)'} "
        f"at {hour:02d}:{minute:02d} ({repeat})"
    )


@app.command(name="list")
def list_alarms() -> None:
    alarms = _store().list_alarms()
    table = Table(title="Alarms")
    table.add_column("ID")
    table.add_column("Time")
    table.add_column("Label")
    table.add_column("Repeat")
    table.add_column("Enabled")
    for alarm in alarms:
        table.add_row(
            alarm.id,
            f"{alarm.hour:02d}:{alarm.minute:02d}",
            alarm.label,
            alarm.recurrence.value,
            "yes" if alarm.enabled else "no",
        )
    console.print(table)


@app.command()
def remove(alarm_id: str) -> None:
    if _store().remove(alarm_id):
        console.print(f"[green]Removed[/green] {alarm_id}")
    else:
        console.print(f"[red]No alarm with id {alarm_id}[/red]")
        raise typer.Exit(code=1)


def _set_enabled(alarm_id: str, value: bool) -> None:
    store = _store()
    alarm = store.get(alarm_id)
    if alarm is None:
        console.print(f"[red]No alarm with id {alarm_id}[/red]")
        raise typer.Exit(code=1)
    alarm.enabled = value
    store.update(alarm)
    console.print(f"[green]{'Enabled' if value else 'Disabled'}[/green] {alarm_id}")


@app.command()
def enable(alarm_id: str) -> None:
    _set_enabled(alarm_id, True)


@app.command()
def disable(alarm_id: str) -> None:
    _set_enabled(alarm_id, False)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_cli.py -v`
Expected: `6 passed`

- [ ] **Step 5: Commit**

```bash
git add src/alarmclock/cli.py tests/test_cli.py
git commit -m "feat: add CLI commands for alarm management (add/list/remove/enable/disable)"
```

---

### Task 11: CLI — Daemon Lifecycle, Snooze/Stop, Install/Uninstall

**Files:**
- Modify: `src/alarmclock/cli.py` (append daemon sub-app, ringing commands, install/uninstall)
- Modify: `tests/test_cli.py` (append tests)

**Interfaces:**
- Consumes: `alarmclock.daemon.start/stop/status` (Task 8), `alarmclock.service.install/uninstall` (Task 9), `alarmclock.ringing.RingingStore` (Task 7), `Recurrence` (Task 2), the existing `app` object from Task 10.
- Produces: `daemon_app` sub-Typer registered on `app` under `daemon` (`daemon start`, `daemon stop`, `daemon status`, `daemon install`, `daemon uninstall`) and top-level `snooze`, `stop` commands on `app`. `stop` auto-deletes the dismissed alarm if it's `Recurrence.ONCE`. Task 14's smoke test exercises these.

- [ ] **Step 1: Write failing tests for daemon/snooze/stop/install commands**

Append to `tests/test_cli.py` (add `from unittest.mock import patch` to the top imports):

```python
from datetime import datetime

from alarmclock.ringing import RingingStore


def test_daemon_status_reports_not_running(isolated_config_dir):
    result = runner.invoke(app, ["daemon", "status"])
    assert result.exit_code == 0
    assert "not running" in result.stdout.lower()


def test_daemon_start_then_stop(isolated_config_dir):
    start_result = runner.invoke(app, ["daemon", "start"])
    assert start_result.exit_code == 0
    assert "started" in start_result.stdout.lower()

    status_result = runner.invoke(app, ["daemon", "status"])
    assert "running" in status_result.stdout.lower()

    stop_result = runner.invoke(app, ["daemon", "stop"])
    assert stop_result.exit_code == 0
    assert "stopped" in stop_result.stdout.lower()


def test_snooze_with_no_ringing_alarm_fails(isolated_config_dir):
    result = runner.invoke(app, ["snooze"])
    assert result.exit_code != 0
    assert "no alarm" in result.stdout.lower()


def test_snooze_ringing_alarm_succeeds(isolated_config_dir):
    from alarmclock.paths import ringing_file

    RingingStore(ringing_file()).enqueue("abc123", datetime(2026, 7, 16, 7, 0))
    result = runner.invoke(app, ["snooze", "--minutes", "5"])
    assert result.exit_code == 0
    assert "snoozed" in result.stdout.lower()


def test_stop_with_no_ringing_alarm_fails(isolated_config_dir):
    result = runner.invoke(app, ["stop"])
    assert result.exit_code != 0


def test_stop_dismisses_ringing_alarm(isolated_config_dir):
    from alarmclock.paths import ringing_file

    ringing = RingingStore(ringing_file())
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))
    result = runner.invoke(app, ["stop"])
    assert result.exit_code == 0
    assert ringing.get_active() is None


def test_stop_auto_deletes_once_alarm_after_dismissal(isolated_config_dir):
    from alarmclock.paths import alarms_file, ringing_file
    from alarmclock.storage import AlarmStore

    runner.invoke(app, ["add", "07:30", "--label", "Flight", "--repeat", "once"])
    alarm_id = AlarmStore(alarms_file()).list_alarms()[0].id

    RingingStore(ringing_file()).enqueue(alarm_id, datetime(2026, 7, 16, 7, 30))
    result = runner.invoke(app, ["stop"])
    assert result.exit_code == 0
    assert AlarmStore(alarms_file()).get(alarm_id) is None


def test_stop_keeps_recurring_alarm_after_dismissal(isolated_config_dir):
    from alarmclock.paths import alarms_file, ringing_file
    from alarmclock.storage import AlarmStore

    runner.invoke(app, ["add", "07:30", "--label", "Wake up", "--repeat", "daily"])
    alarm_id = AlarmStore(alarms_file()).list_alarms()[0].id

    RingingStore(ringing_file()).enqueue(alarm_id, datetime(2026, 7, 16, 7, 30))
    result = runner.invoke(app, ["stop"])
    assert result.exit_code == 0
    assert AlarmStore(alarms_file()).get(alarm_id) is not None


def test_daemon_install_then_uninstall(isolated_config_dir):
    with patch("alarmclock.cli.service_module.install") as mock_install, \
         patch("alarmclock.cli.service_module.uninstall") as mock_uninstall:
        install_result = runner.invoke(app, ["daemon", "install"])
        assert install_result.exit_code == 0
        mock_install.assert_called_once()

        uninstall_result = runner.invoke(app, ["daemon", "uninstall"])
        assert uninstall_result.exit_code == 0
        mock_uninstall.assert_called_once()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_cli.py -v -k "daemon or snooze or stop"`
Expected: FAIL — `daemon`/`snooze`/`stop` are not registered commands.

- [ ] **Step 3: Extend cli.py with daemon, ringing, and install/uninstall commands**

Append to `src/alarmclock/cli.py`:

```python
from datetime import datetime

from alarmclock import daemon as daemon_module
from alarmclock import service as service_module
from alarmclock.models import Recurrence
from alarmclock.paths import ringing_file
from alarmclock.ringing import RingingStore

daemon_app = typer.Typer(help="Manage the alarm daemon")
app.add_typer(daemon_app, name="daemon")


def _ringing() -> RingingStore:
    return RingingStore(ringing_file())


@daemon_app.command("start")
def daemon_start() -> None:
    try:
        pid = daemon_module.start()
    except RuntimeError as exc:
        console.print(f"[yellow]{exc}[/yellow]")
        raise typer.Exit(code=1)
    console.print(f"[green]Daemon started[/green] (pid {pid})")


@daemon_app.command("stop")
def daemon_stop() -> None:
    if daemon_module.stop():
        console.print("[green]Daemon stopped[/green]")
    else:
        console.print("[yellow]Daemon was not running[/yellow]")


@daemon_app.command("status")
def daemon_status() -> None:
    pid = daemon_module.status()
    if pid is None:
        console.print("[yellow]Daemon is not running[/yellow]")
    else:
        console.print(f"[green]Daemon is running[/green] (pid {pid})")


@daemon_app.command("install")
def daemon_install() -> None:
    service_module.install()
    console.print("[green]Daemon installed[/green] and will start automatically on login")


@daemon_app.command("uninstall")
def daemon_uninstall() -> None:
    service_module.uninstall()
    console.print("[green]Daemon uninstalled[/green] and stopped")


@app.command()
def snooze(minutes: int = typer.Option(9, "--minutes", "-m", help="Minutes to snooze")) -> None:
    state = _ringing().snooze_active(minutes, datetime.now())
    if state is None:
        console.print("[yellow]No alarm is currently ringing[/yellow]")
        raise typer.Exit(code=1)
    console.print(f"[green]Snoozed for {minutes} minutes[/green]")


@app.command()
def stop() -> None:
    dismissed = _ringing().dismiss_active()
    if dismissed is None:
        console.print("[yellow]No alarm is currently ringing[/yellow]")
        raise typer.Exit(code=1)
    alarm = _store().get(dismissed.alarm_id)
    if alarm is not None and alarm.recurrence == Recurrence.ONCE:
        _store().remove(alarm.id)
    console.print("[green]Alarm dismissed[/green]")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_cli.py -v`
Expected: `15 passed`. Note: `test_daemon_start_then_stop` spawns a real subprocess (~1-2s).

- [ ] **Step 5: Commit**

```bash
git add src/alarmclock/cli.py tests/test_cli.py
git commit -m "feat: add CLI daemon lifecycle, snooze/stop, and install/uninstall commands"
```

---

### Task 12: Non-Blocking Keypress Reader

**Files:**
- Create: `src/alarmclock/keyinput.py`
- Test: `tests/test_keyinput.py`

**Interfaces:**
- Consumes: nothing beyond the standard library (`termios`/`tty` are POSIX-only, per Global Constraints).
- Produces: `read_key_nonblocking(timeout: float = 0.1) -> str | None`. Task 13 (dashboard) calls this in its render loop.

- [ ] **Step 1: Write failing test for the non-tty fallback path**

Create `tests/test_keyinput.py`:

```python
import io

from alarmclock.keyinput import read_key_nonblocking


def test_read_key_nonblocking_returns_none_when_stdin_is_not_a_tty(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("x"))
    assert read_key_nonblocking(timeout=0.05) is None
```

Note: the real terminal-reading path (`termios`/`tty`/`select`) requires an actual TTY and is exercised manually via `alarmclock dashboard` in Task 13's manual verification step, not by this unit test.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_keyinput.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.keyinput'`.

- [ ] **Step 3: Implement keyinput.py**

Create `src/alarmclock/keyinput.py`:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_keyinput.py -v`
Expected: `1 passed`

- [ ] **Step 5: Commit**

```bash
git add src/alarmclock/keyinput.py tests/test_keyinput.py
git commit -m "feat: add non-blocking single keypress reader for the dashboard"
```

---

### Task 13: Live TUI Dashboard

**Files:**
- Create: `src/alarmclock/dashboard.py`
- Modify: `src/alarmclock/cli.py` (register `dashboard` command)
- Test: `tests/test_dashboard.py`
- Test: `tests/test_cli.py` (append one test for command registration)

**Interfaces:**
- Consumes: `AlarmStore` (Task 4), `RingingStore`/`RingingEntry` (Task 7), `next_fire_time` (Task 3), `read_key_nonblocking` (Task 12), `Recurrence` (Task 2), path helpers (Task 1).
- Produces: `render(store, ringing, now) -> rich.console.Group`; `run_dashboard(iterations: int | None = None) -> None`. Registered on `app` as the `dashboard` command. `d` dismisses the active queue entry and auto-deletes it if it was `Recurrence.ONCE`, mirroring the CLI `stop` command's behavior (Task 11) — the two are kept as small independent implementations rather than sharing a helper module, to avoid a `cli.py`↔`dashboard.py` import cycle (`cli.py` already imports `dashboard.run_dashboard`).

- [ ] **Step 1: Write failing tests for render() and run_dashboard()**

Create `tests/test_dashboard.py`:

```python
from datetime import datetime
from unittest.mock import patch

from rich.console import Console

from alarmclock.dashboard import render, run_dashboard
from alarmclock.models import Alarm, Recurrence
from alarmclock.ringing import RingingStore
from alarmclock.storage import AlarmStore


def _render_to_text(renderable) -> str:
    console = Console(record=True, width=100)
    console.print(renderable)
    return console.export_text()


def test_render_shows_alarm_list(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    store.add(Alarm.create(label="Wake up", hour=7, minute=0, recurrence=Recurrence.DAILY))
    ringing = RingingStore(tmp_path / "ringing.json")

    text = _render_to_text(render(store, ringing, datetime(2026, 7, 16, 6, 0)))

    assert "Wake up" in text
    assert "07:00" in text


def test_render_shows_ringing_banner_when_alarm_ringing(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    ringing = RingingStore(tmp_path / "ringing.json")
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))

    text = _render_to_text(render(store, ringing, datetime(2026, 7, 16, 7, 0)))

    assert "RINGING" in text
    assert "abc123" in text


def test_render_shows_waiting_hint_when_queue_has_more_than_one(tmp_path):
    store = AlarmStore(tmp_path / "alarms.json")
    ringing = RingingStore(tmp_path / "ringing.json")
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))
    ringing.enqueue("def456", datetime(2026, 7, 16, 7, 0))

    text = _render_to_text(render(store, ringing, datetime(2026, 7, 16, 7, 0)))

    assert "1 more waiting" in text


def test_run_dashboard_stops_after_requested_iterations(tmp_path, monkeypatch):
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(tmp_path))
    with patch("alarmclock.dashboard.read_key_nonblocking", return_value=None) as mock_key:
        run_dashboard(iterations=3)
    assert mock_key.call_count == 3


def test_run_dashboard_snoozes_on_s_keypress(tmp_path, monkeypatch):
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(tmp_path))
    ringing = RingingStore(tmp_path / "ringing.json")
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))

    with patch("alarmclock.dashboard.read_key_nonblocking", return_value="s"):
        run_dashboard(iterations=1)

    assert ringing.get_active() is None


def test_run_dashboard_dismisses_on_d_keypress(tmp_path, monkeypatch):
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(tmp_path))
    ringing = RingingStore(tmp_path / "ringing.json")
    ringing.enqueue("abc123", datetime(2026, 7, 16, 7, 0))

    with patch("alarmclock.dashboard.read_key_nonblocking", return_value="d"):
        run_dashboard(iterations=1)

    assert ringing.list_all() == []


def test_run_dashboard_dismiss_auto_deletes_once_alarm(tmp_path, monkeypatch):
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(tmp_path))
    store = AlarmStore(tmp_path / "alarms.json")
    alarm = Alarm.create(label="Flight", hour=7, minute=0, recurrence=Recurrence.ONCE)
    store.add(alarm)
    ringing = RingingStore(tmp_path / "ringing.json")
    ringing.enqueue(alarm.id, datetime(2026, 7, 16, 7, 0))

    with patch("alarmclock.dashboard.read_key_nonblocking", return_value="d"):
        run_dashboard(iterations=1)

    assert store.get(alarm.id) is None


def test_run_dashboard_quits_on_q_keypress(tmp_path, monkeypatch):
    monkeypatch.setenv("ALARMCLOCK_CONFIG_DIR", str(tmp_path))
    with patch("alarmclock.dashboard.read_key_nonblocking", return_value="q") as mock_key:
        run_dashboard(iterations=5)
    assert mock_key.call_count == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_dashboard.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alarmclock.dashboard'`.

- [ ] **Step 3: Implement dashboard.py**

Create `src/alarmclock/dashboard.py`:

```python
from __future__ import annotations

from datetime import datetime

from rich.console import Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table

from alarmclock.keyinput import read_key_nonblocking
from alarmclock.models import Recurrence
from alarmclock.paths import alarms_file, ringing_file
from alarmclock.ringing import RingingStore
from alarmclock.scheduler import next_fire_time
from alarmclock.storage import AlarmStore


def render(store: AlarmStore, ringing: RingingStore, now: datetime) -> Group:
    table = Table(title="Alarms")
    table.add_column("ID")
    table.add_column("Time")
    table.add_column("Label")
    table.add_column("Repeat")
    table.add_column("Next fire")
    for alarm in store.list_alarms():
        fire = next_fire_time(alarm, now)
        table.add_row(
            alarm.id,
            f"{alarm.hour:02d}:{alarm.minute:02d}",
            alarm.label,
            alarm.recurrence.value,
            fire.strftime("%a %H:%M") if fire else "-",
        )

    clock_panel = Panel(now.strftime("%Y-%m-%d %H:%M:%S"), title="Now")

    active = ringing.get_active()
    if active is not None:
        waiting_count = len(ringing.list_all()) - 1
        hint = f" ({waiting_count} more waiting)" if waiting_count > 0 else ""
        ring_panel = Panel(
            f"[bold red]RINGING[/bold red] (alarm {active.alarm_id}) "
            f"- press [s] to snooze, [d] to dismiss{hint}",
            title="Alert",
        )
        return Group(clock_panel, ring_panel, table)
    return Group(clock_panel, table)


def run_dashboard(iterations: int | None = None) -> None:
    store = AlarmStore(alarms_file())
    ringing = RingingStore(ringing_file())
    count = 0

    with Live(render(store, ringing, datetime.now()), refresh_per_second=2) as live:
        while iterations is None or count < iterations:
            key = read_key_nonblocking(timeout=0.5)
            count += 1
            if key == "q":
                break
            if key == "s":
                ringing.snooze_active(9, datetime.now())
            elif key == "d":
                dismissed = ringing.dismiss_active()
                if dismissed is not None:
                    alarm = store.get(dismissed.alarm_id)
                    if alarm is not None and alarm.recurrence == Recurrence.ONCE:
                        store.remove(alarm.id)
            live.update(render(store, ringing, datetime.now()))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_dashboard.py -v`
Expected: `8 passed`

- [ ] **Step 5: Write failing test for the `dashboard` CLI command**

Append to `tests/test_cli.py`:

```python
def test_dashboard_command_registered(isolated_config_dir):
    with patch("alarmclock.cli.run_dashboard") as mock_run:
        result = runner.invoke(app, ["dashboard", "--iterations", "1"])
    assert result.exit_code == 0
    mock_run.assert_called_once_with(iterations=1)
```

- [ ] **Step 6: Run test to verify it fails**

Run: `uv run pytest tests/test_cli.py -v -k dashboard`
Expected: FAIL — no `dashboard` command registered.

- [ ] **Step 7: Register the dashboard command in cli.py**

Append to `src/alarmclock/cli.py`:

```python
from alarmclock.dashboard import run_dashboard


@app.command()
def dashboard(
    iterations: int = typer.Option(
        None, "--iterations", help="Stop after N refresh cycles (used by tests); omit to run forever"
    ),
) -> None:
    run_dashboard(iterations=iterations)
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `uv run pytest tests/test_cli.py -v -k dashboard`
Expected: `1 passed`

- [ ] **Step 9: Commit**

```bash
git add src/alarmclock/dashboard.py src/alarmclock/cli.py tests/test_dashboard.py tests/test_cli.py
git commit -m "feat: add live Rich TUI dashboard with queue-aware keypress snooze/dismiss"
```

---

### Task 14: Packaging Verification, README, and End-to-End Smoke Test

**Files:**
- Create: `README.md`
- Test: `tests/test_e2e.py`

**Interfaces:**
- Consumes: the full public CLI surface built in Tasks 10-11, 13 (`app`), plus `AlarmStore`/`RingingStore`.
- Produces: nothing new — this task verifies the whole system works together as installed.

- [ ] **Step 1: Write a failing end-to-end smoke test**

Create `tests/test_e2e.py`:

```python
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
```

- [ ] **Step 2: Run the full test suite**

Run: `uv run pytest -v`
Expected: All tests across every module `PASS` (models, scheduler, storage, sound, notify, ringing, daemon, service, cli, keyinput, dashboard, e2e).

- [ ] **Step 3: Write README.md**

Create `README.md`:

```markdown
# alarmclock

A CLI-based alarm clock with a background daemon, recurring alarms, a FIFO ringing queue with snooze, and a live terminal dashboard.

## Install

Requires [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uv sync --extra dev
```

## Usage

Every command below runs inside the uv-managed environment via `uv run` — no manual `source .venv/bin/activate` needed (though activating `.venv` and dropping the `uv run` prefix works too):

```bash
# Add alarms
uv run alarmclock add 07:30 --label "Wake up" --repeat daily
uv run alarmclock add 09:00 --label "Standup" --repeat weekdays
uv run alarmclock add 18:00 --label "Gym" --repeat mon,wed,fri

# List / manage alarms
uv run alarmclock list
uv run alarmclock disable <id>
uv run alarmclock enable <id>
uv run alarmclock remove <id>

# Run the daemon just for this session
uv run alarmclock daemon start
uv run alarmclock daemon status
uv run alarmclock daemon stop

# Or install it to auto-start on login and survive reboots
uv run alarmclock daemon install
uv run alarmclock daemon uninstall

# When an alarm rings (only the front of the queue sounds at a time)
uv run alarmclock snooze --minutes 9
uv run alarmclock stop      # dismiss; a once-alarm is removed automatically

# Live dashboard (current time, alarm list, countdown, ringing/queue banner)
uv run alarmclock dashboard
```

Inside the dashboard: press `s` to snooze the currently ringing alarm, `d` to dismiss it, `q` to quit (the daemon keeps running independently of the dashboard).

## Known limitations

- macOS and Linux only.
- If the machine is asleep or the daemon isn't running through an alarm's exact scheduled minute, that occurrence is skipped rather than fired late (see `docs/adr/0001-never-fire-missed-alarms-late.md`). Keep the machine awake across alarm times for reliable wake-ups.

## Tests

```bash
uv run pytest -v
```
```

- [ ] **Step 4: Commit**

```bash
git add README.md tests/test_e2e.py
git commit -m "docs: add README and end-to-end smoke test"
```

---

## Self-Review Notes

- **Spec coverage:** multiple named alarms (Tasks 2, 4, 10), recurring alarms daily/weekdays/custom days (Tasks 2, 3), snooze (Tasks 7, 8, 11), live TUI dashboard (Tasks 12, 13), background daemon that fires alarms without an open terminal and survives reboot (Tasks 8, 9), sound + OS notification alerts (Tasks 5, 6, 8). All resolved design questions from the grilling session are reflected: never-fire-late (ADR 1, Task 3), FIFO ringing queue (Task 7, 8, 13), once-alarm auto-delete (Tasks 11, 13), accepted storage race (Task 4 note), self-registering daemon PID (Task 8), launchd/systemd auto-start (ADR 2, Task 9), blocking sound kept as-is (Task 5).
- **Type/signature consistency verified:** `RingingStore`'s queue API (`list_all`/`get_active`/`enqueue`/`dismiss_active`/`snooze_active`/`promote_expired_snoozes`) is identical between Task 7's tests, Task 8's `tick()`, Task 11's CLI commands, and Task 13's dashboard. `daemon.stop()` is called consistently by Task 9's `service.install()`/`uninstall()` and Task 11's `daemon stop` command. `run_dashboard(iterations: int | None = None)` matches its call from the `dashboard` CLI command in Task 13.
- **No placeholders:** every step above contains complete, runnable code.
