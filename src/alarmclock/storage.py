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
