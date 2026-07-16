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
