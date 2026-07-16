# TODO — Parallel Task Dispatch for CLI Alarm Clock

Full task detail (files, code, test steps, exact commands) lives in `plan.md`. This file is the dispatch sheet: which tasks can run in parallel, in which wave, and what each depends on.

Recommended execution: **superpowers:subagent-driven-development** — one fresh subagent per task below, dispatched wave by wave. Do not start a task until every task in "Depends on" is committed.

## Wave 0 — must run first, alone

- [ ] **Task 1 — Project scaffolding + config paths** (`pyproject.toml`, `src/alarmclock/paths.py`, `tests/conftest.py`)
  Depends on: nothing. Blocks: everything else.

## Wave 1 — run in parallel (5 agents), all depend only on Task 1

- [ ] **Task 2 — Alarm model + time/recurrence parsing** (`src/alarmclock/models.py`)
- [ ] **Task 5 — Sound playback** (`src/alarmclock/sound.py`)
- [ ] **Task 6 — OS notification wrapper** (`src/alarmclock/notify.py`)
- [ ] **Task 7 — RingingStore FIFO queue** (`src/alarmclock/ringing.py`)
- [ ] **Task 12 — Non-blocking keypress reader** (`src/alarmclock/keyinput.py`)

## Wave 2 — run in parallel (2 agents), depend on Task 2

- [ ] **Task 3 — Scheduler pure functions** (`src/alarmclock/scheduler.py`)
  Depends on: Task 2
- [ ] **Task 4 — AlarmStore persistence** (`src/alarmclock/storage.py`)
  Depends on: Task 2

## Wave 3 — run in parallel (3 agents)

- [ ] **Task 8 — Daemon tick loop + self-registering start/stop/status** (`src/alarmclock/daemon.py`)
  Depends on: Task 3, Task 4, Task 5, Task 6, Task 7
- [ ] **Task 10 — CLI alarm management commands** (`src/alarmclock/cli.py`: add/list/remove/enable/disable)
  Depends on: Task 2, Task 3, Task 4
- [ ] **Task 13 — Live TUI dashboard** (`src/alarmclock/dashboard.py`)
  Depends on: Task 3, Task 4, Task 7, Task 12
  *Note: this task also appends a `dashboard` command to `cli.py` — it must merge with, not overwrite, whatever Task 10 already wrote there. If Task 10 and Task 13 are dispatched to different agents in the same wave, merge `cli.py` by hand (or serialize these two specifically) before starting Task 11.*

## Wave 4 — single agent, depends on Task 8

- [ ] **Task 9 — OS service integration (launchd/systemd install/uninstall)** (`src/alarmclock/service.py`)
  Depends on: Task 1, Task 8

## Wave 5 — sequential, single agent

- [ ] **Task 11 — CLI daemon lifecycle + snooze/stop + install/uninstall commands** (`src/alarmclock/cli.py` additions)
  Depends on: Task 7, Task 8, Task 9, Task 10 (and the merged `cli.py` from Task 13)

## Wave 6 — final, single agent

- [ ] **Task 14 — README + end-to-end smoke test + full suite verification**
  Depends on: Task 10, Task 11, Task 13

---

## What changed after the grill-with-docs design review

The original 13-task plan was revised after resolving nine open design questions (see `CONTEXT.md` and `docs/adr/` for the durable record):

- `RingingStore` (Task 7) became a FIFO queue instead of a single slot, so simultaneous alarms queue instead of one silently getting dropped — this rippled into Task 8's `tick()`, Task 11's CLI commands, and Task 13's dashboard.
- The daemon (Task 8) now self-registers its own PID inside `run_forever()` instead of the launching process writing it, so `daemon status`/`stop` work the same whether started manually or by an OS service.
- A new Task 9 adds launchd (macOS) / systemd --user (Linux) install/uninstall so the daemon can survive logout and reboot, not just terminal close.
- `once`-recurrence alarms now auto-delete from `alarms.json` the moment they're dismissed (CLI `stop` in Task 11, dashboard `d` key in Task 13).
- Two decisions were left as accepted, undocumented-in-code risks rather than driving new tasks: alarms never fire late if missed (ADR 0001) and `AlarmStore` get-then-update races are not made atomic. Sound playback stays blocking (Task 5, unchanged).

## Dispatch checklist per task (any agent, any wave)

1. Read the task's section in `plan.md` in full before writing code.
2. Follow the steps in order: write failing test → run to confirm failure → implement → run to confirm pass → commit.
3. Do not touch files outside the task's `Files:` list except where explicitly noted (Task 11 and Task 13 both touch `cli.py` — see the Wave 3 note above).
4. Commit with the exact message given in the task's final step (or an equivalent conventional-commit message if the agent generates its own).
5. Report back which tests pass and the final commit hash before the next wave starts.

## Fallback if not running agents in parallel

Execute Tasks 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11 → 12 → 13 → 14 in strict numeric order (Task 12 can move anywhere before Task 13; everything else respects the dependency graph above).
