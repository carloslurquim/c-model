# Scheduler

The scheduler stores task registrations, runs, and events in SQLite with WAL
mode. Registered units are Python files; legacy `.cm` units are unsupported.

`schedule add FILE.py --every 1m` or `schedule add FILE.py --cron "0 8 * * *"`
registers a Python script unit.
`schedule list` and `tasks definitions` show registered task definitions.
`tasks list` shows execution runs. Intervals shorter than 60 seconds are
rejected with CM-E201; legacy short intervals are preserved but never fired.
`daemon` runs due tasks in the foreground. The `service` commands are
experimental; set `[experiments] jobs = true` to generate, install, enable,
start, or uninstall a user systemd unit for the daemon. Installation writes
`~/.config/systemd/user/cmodel.service` with a `WorkingDirectory` and reloads
the user systemd manager.

Schedules use `every("1m")` or five-field `cron("0 8 * * *")`. Cron fields
accept numbers, ranges, lists, steps, and month or weekday names. Invalid
expressions fail with CM-E201. Cron evaluation uses UTC internally, searches
up to five years ahead so leap-day expressions such as `0 8 29 2 *` work, and
applies deterministic jitter in the range +/-30 seconds by default. Intervals
shorter than 60 seconds are rejected at registration and execution. The injectable clock in
`cmodel.runtime.scheduler.Scheduler` keeps firing tests deterministic.

Jitter comes from a hash of the task name and fire time. The same task and
time always produce the same offset. Cancellation signals the child process
group with SIGTERM, then SIGKILL after a short wait. A `running` row whose
worker is gone becomes `interrupted` at the next daemon start.

An active run is claimed in one SQLite transaction. A second claim records a
skipped run. Registration stores a SHA-256 hash and the declared capabilities;
a changed file fails with CM-E705 at execution time. See
[Security](security.md#scheduled-execution) for policy enforcement details.

`jobs.spawn` remains sequential and experimental. It requires the `exec`
capability, the `[experiments] jobs = true` flag, and is blocked in runner mode.
Retention prunes events older than 30 days and caps each run at 2,000 events.
