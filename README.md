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
