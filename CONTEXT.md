# alarmclock

A CLI-based alarm clock: a background daemon fires scheduled Alarms with sound and an OS notification, and a live terminal dashboard shows and lets you act on them.

## Language

**Alarm**:
A scheduled wake time with a label and a Recurrence, persisted until removed. Exists whether or not it has ever fired.
_Avoid_: Reminder, timer, event

**Recurrence**:
How often an Alarm repeats: once, daily, on weekdays, or on a custom set of days.
_Avoid_: Repeat rule, schedule, cron

**Ringing Queue**:
The ordered list of Alarms that have fired and are awaiting dismissal or snooze. Only one entry is the active alarm (sounding/notifying) at a time; the rest wait their turn.
_Avoid_: Ringing state, alert queue

**Active alarm**:
The single entry at the front of the Ringing Queue that is currently sounding and eligible to be snoozed or dismissed. An Alarm that is snoozed stops being active until its snooze expires.
_Avoid_: Current alarm, firing alarm

**Snooze**:
Deferring the active alarm's re-ring by a chosen number of minutes without removing it from the Ringing Queue. A snoozed alarm cedes the active slot to the next unsnoozed entry in the queue, if any.
_Avoid_: Postpone, delay
