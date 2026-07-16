# Alarms never fire late — always roll to the next occurrence

The daemon only fires an alarm when its scheduled time matches the current minute at the moment it ticks. If the machine was asleep or the daemon wasn't running through that minute (e.g. laptop lid closed overnight), the daemon skips straight to computing the *next* occurrence rather than firing late when it wakes. We chose this over a "grace window" (fire if within N minutes of the missed time) for predictability: an alarm either rings at its exact time or doesn't ring that cycle — never at some arbitrary later time.

## Consequences

- Known limitation: an alarm can silently fail to ring if the machine sleeps through its scheduled minute. Reliable use requires keeping the machine awake (e.g. caffeinate, disabled sleep, plugged in) across alarm times.
- If this limitation proves unacceptable in practice, revisit with a grace-window or "fire on next wake if missed within N minutes" policy in `alarmclock.scheduler`.
