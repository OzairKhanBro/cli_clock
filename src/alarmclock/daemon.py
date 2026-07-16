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
