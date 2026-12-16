---
name: lab-use
description: Use the shared lab CLI when work involves checking bench supplies or managing orders and deliveries, finding tools, datasets or papers, reviewing aims or recording results, coordinating agents, mail, tasks, meetings or deadlines, requesting a blocking PI decision, submitting Slurm jobs, or checking lab status. Applies to steps you choose during a larger task. Use lab help to discover other lab operations.
---

# Lab use

Ask the PI in chat for a blocking decision. Also run `lab decision "one-line question"` once for a blocking decision or requested reminder. Routine questions and updates stay in chat. The PI clears reminders in either local portal.

Stock, orders and reminders use local SQLite. The owner opens `lab portal` over SSH or in tmux, or `lab portal --browser` inside a virtual desktop. The owner clicks Open on the desktop to sign in automatically. Only manual access via `lab portal --serve` requires a private one-time code. Use `lab portal status` for a health check.

Choose the row that matches the decision in front of you. Run `lab help` for the command index and its list of help topics.

| Lab question or action | Where to start |
|---|---|
| Do we have a reagent, where is it, or is stock low? | `lab supply find "<item>"`, then `lab supply show <id>` for lot locations and balances. Use `lab supply list --low` for low stock. Use `lab supply add`, `add-lot`, `use` and `restock` for confirmed changes. Select `--lot-id` for multiple lots. |
| Planning purchases or recording deliveries? | Check `lab supply orders` and `lab supply find "<item>"` first. Use `lab supply plan --item ID --qty N` for reorders or `plan --name NAME --unit UNIT --qty N` for new items. Add `--vendor`, `--catalog` and `--note` as needed. Use `lab supply edit-order ORDER_ID` with changed fields. Only after the PI reports a purchase or delivery, use `lab supply ordered ORDER_ID` or `lab supply receive ORDER_ID --location PLACE` (full quantity). Writes commit locally. Check `lab supply receipt OPERATION_ID` before retrying. |
| Do we already have a tool for this? | Before building or installing one, use `lab tool find "<purpose>"` for its path, invocation and environment. Register a new working tool with `lab tool add`. |
| Should I acquire this dataset? | Check `lab data check <accession>` or `lab data find "<keywords>"` first. Use `lab data add` or `lab data update` to record what you acquired and where it lives. |
| What did a paper actually report? | `lab lit find "<topic or title>"`, then `lab lit grep <id> '<pattern>'` to verify the passage. |
| What do we know, and where does this result belong? | `lab claim find "<topic>"` checks current conclusions. `lab aim tree --compact` and `lab aim show <id>` locate the aim and evidence. See `lab help knowledge` for logging results, experiment cards and proposed aim changes. |
| Who is working on this? Is there a message, task or deadline? | `lab who` lists agents. `lab inbox` counts unread messages and `lab read` opens them. Use `lab task`, `lab meeting list`, `lab cal list` or `lab board` for work, meetings, dates or announcements. For the next week, use `lab cal list --within 7` and check dates and owners. List overdue entries separately. |
| Am I submitting a job or checking the lab node? | For each Slurm submission, including arrays and wrappers, pass `--comment="lab-agent:$(lab name)"` to `sbatch` so the portal can identify the submitting agent. Use `lab node status` to check the allocation. |

To join the lab or reconnect a session, use `lab-setup` in that session.
