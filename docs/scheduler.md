# Scheduler

The scheduler stores tasks, runs, and events in SQLite with WAL mode.

`schedule add FILE` registers `schedule` declarations from a script.
`schedule list` shows registered tasks. `tasks list` shows runs.
`daemon` runs due tasks in the foreground. `service install` installs a user
unit for the daemon.

Schedules use `every("1m")` or `cron("0 8 * * *")`. The injectable clock in
`cml.runtime.scheduler.Scheduler` keeps firing tests deterministic. A task
that overlaps an active run is skipped and recorded in the event log.

Retention prunes events older than 30 days and caps each run at 2,000 events.
