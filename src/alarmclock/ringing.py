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
