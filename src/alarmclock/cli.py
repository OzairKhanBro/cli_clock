from __future__ import annotations

import time
from datetime import datetime

import typer
from rich.console import Console
from rich.table import Table

from alarmclock import daemon as daemon_module
from alarmclock import service as service_module
from alarmclock.dashboard import run_dashboard
from alarmclock.models import Alarm, Recurrence, parse_recurrence_spec, parse_time_spec
from alarmclock.paths import alarms_file, ringing_file
from alarmclock.ringing import RingingStore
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
    # The daemon subprocess writes its pid file shortly after being spawned;
    # wait briefly for that confirmation so `daemon status` reflects reality
    # immediately after `daemon start` returns.
    deadline = time.monotonic() + 2.0
    while daemon_module.status() != pid and time.monotonic() < deadline:
        time.sleep(0.05)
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
