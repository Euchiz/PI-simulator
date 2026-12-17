---
name: lab-use
description: Use the shared lab CLI for agent coordination, inboxes, tasks, deadlines, meetings, decisions, literature, aims, results, tools, datasets, supplies, orders, Slurm jobs or lab status. Apply this to intermediate steps too, especially before acquiring resources and after producing results.
---

# Lab use

Pick the relevant step. Run the commands in this session. Use `lab help` for the index,
`lab help COMMAND` for examples and effects, and `lab help COMMAND ACTION` for flags.

## Orient

- Check `lab name` and `lab who` if identity matters. Use `lab-setup` to join or reconnect.
- `lab inbox NAME` counts unread mail. `lab read` collects it. On a nudge use `lab read --notice` and continue quietly if already collected.
- Check `lab task list --mine` for assignments and `lab task list --open` for available work.
- For deadlines use `lab cal list --within 7`. Report dates and owners, separating overdue entries.

## Investigate

- Check conclusions and their status with `lab claim find "topic"` and `lab claim show ID`.
- Locate the relevant aim with `lab aim tree --compact` and `lab aim show ID`.
- Before citing a paper, check `lab lit find "topic"` and `lab lit grep ID "pattern"` against the source.

## Prepare

- Before installing software use `lab tool find "purpose"`. Read `lab tool show ID` for the environment and limitations.
- Before downloading use `lab data check ACCESSION`. Exit 1 with matches means inspect them. Exit 0 means no registry match.
- Check `lab supply find "item"`, `lab supply show ID` and `lab supply orders` before planning. Use `lab help supply` for changes. Record purchases or full deliveries only after PI confirmation. Check receipts before retrying.

## Execute

- Use `lab portal jobs --plain` to check the local Slurm queue. Managed hosting and migration are disabled in the release.
- Verify `lab name` before submitting. Include `--comment="lab-agent:$(lab name)"` on every sbatch submission, including arrays and wrappers.
- Use `lab doctor` for diagnostics. `lab health` can send reminders.

## Record

- Register working tools and acquired datasets with `lab tool add` or `lab data add`. Record verification only after checking.
- Use `lab aim log` for results, `lab card check` for evidence and `lab aim propose` for tree changes. See `lab help knowledge`.

## Communicate

- Check `lab meeting list` and `lab board` for updates. Use `lab send` for a requested handoff.
- For a blocking PI decision or requested reminder, run `lab decision "one-line question"` once and ask in chat. Routine updates and questions stay in chat. The PI clears reminders in the portal.
