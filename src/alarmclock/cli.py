from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from alarmclock.dashboard import run_dashboard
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


@app.command()
def dashboard(
    iterations: int = typer.Option(
        None, "--iterations", help="Stop after N refresh cycles (used by tests); omit to run forever"
    ),
) -> None:
    run_dashboard(iterations=iterations)
