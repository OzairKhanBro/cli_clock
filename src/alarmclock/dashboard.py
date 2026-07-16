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
