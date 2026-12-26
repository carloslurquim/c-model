# Scheduler

The scheduler stores task registrations, runs, and events in SQLite with WAL
mode. Registered units are Python files; legacy `.cm` units are unsupported.

`schedule add FILE.py --every 1m` or `schedule add FILE.py --cron "0 8 * * *"`
registers a Python script unit.
`schedule list` shows registered tasks. `tasks list` shows runs.
`daemon` runs due tasks in the foreground. `service install` is experimental;
set `[experiments] jobs = true` to install a user
unit for the daemon.

Schedules use `every("1m")` or five-field `cron("0 8 * * *")`. Cron fields
accept numbers, ranges, lists, steps, and month or weekday names. Invalid
expressions fail with CM-E201. The injectable clock in
`cmodel.runtime.scheduler.Scheduler` keeps firing tests deterministic.

Jitter comes from a hash of the task name and fire time. The same task and
time always produce the same offset. Cancellation signals the child process
group with SIGTERM, then SIGKILL after a short wait. A `running` row whose
worker is gone becomes `interrupted` at the next daemon start.

An active run is claimed in one SQLite transaction. A second claim records a
skipped run. Registration stores a SHA-256 hash and the declared capabilities;
a changed file fails with CM-E705 at execution time. See
[Security](security.md#scheduled-execution) for policy enforcement details.

`jobs.spawn` remains sequential and experimental; set `[experiments] jobs = true`
before using it. Retention prunes events older than 30 days and caps each run
at 2,000 events.
