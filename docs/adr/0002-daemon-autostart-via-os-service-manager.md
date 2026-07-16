# Daemon auto-starts on login/boot via the OS service manager

A daemon that only survives the current session defeats the point of "alarms fire with no terminal open" the first time the machine reboots. We're adding `alarmclock daemon install`/`uninstall`, which register the daemon with the platform's native service manager — a launchd user agent on macOS, a systemd user unit on Linux — so it starts automatically on login and survives reboots, in addition to the existing session-scoped `daemon start`/`stop`.

## Consequences

- Two platform-specific integrations to write and test (launchd plist generation/`launchctl`, systemd unit generation/`systemctl --user`), on top of the already-planned manual daemon lifecycle.
- Manual `daemon start`/`stop`/`status` and the installed service must not fight each other or spawn duplicate daemons — see the follow-up decision on unifying PID registration.
