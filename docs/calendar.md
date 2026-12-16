# Calendar and deadlines

Calendar entries have an owner, a date and a reminder schedule. An entry can stand alone or
refer to a task. The calendar uses `$LAB_HOME/calendar.db`. Both local portals display the same dates.

## Add and review entries

Use a registered mailbox from `lab who` as the owner. Replace the sample name and date
with your own. The optional time and time zone appear in notices. Reminders use calendar days.

```bash
lab cal add --title "Report due" --on 2027-06-30 --at 17:00 --tz UTC --owner analysis
lab cal list --within 30
lab cal list --all
```

Use `lab cal show ID` for details, `lab cal done ID` to record completion, or
`lab cal drop ID` to stop tracking a cancelled event. Use the numeric ID printed by `lab cal list`.

## Delivery

Dates appear immediately. Notifications require a calendar check. Run `lab cal tick --dry-run`
to preview notices without sending mail. Use `--today YYYY-MM-DD` with `--dry-run` to simulate
another date. A live `lab cal tick` sends due notices to the entry owner and records which
thresholds have fired. Check the owner and delivery output if a notice fails. The check records
a threshold even if delivery fails.

`lab health` includes a live calendar check. A [managed Slurm host](compute-node-mode.md)
runs it daily. For a generic installation, schedule the check separately if reminders are needed.
Installation alone starts no recurring checks.

## Schedule

| Entry kind | Default lead times in days |
| --- | --- |
| `deadline` | 30, 14, 7, 3, 1, 0 |
| `milestone` | 14, 7, 3, 1, 0 |
| `info` | 7, 1, 0 |

Select a kind with `--kind` and override the lead times with `--lead 14,7,1,0`.
If several thresholds have passed, the next check sends one notice at the current urgency.
For example, a deadline added five days before its due date gets a single `SOON` notice.

An open deadline can trigger another overdue reminder each week. Milestones and informational
entries get a single overdue reminder. Completing or dropping an entry stops further checks.
