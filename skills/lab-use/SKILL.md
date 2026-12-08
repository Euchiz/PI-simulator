---
name: lab-use
description: Use the shared lab CLI when work involves checking bench supplies, finding tools, datasets or papers, reviewing aims or recording results, coordinating agents, mail, tasks, meetings or deadlines, submitting Slurm jobs, or checking lab status. Applies to steps you choose during a larger task. Use lab help to discover other lab operations.
---

# Lab use

Choose the row that matches the decision in front of you. Run `lab help` for the command index and its list of help topics.

| Lab question or action | Where to start |
|---|---|
| Do we have a reagent, where is it, or is stock low? | `lab supply find "<item>"`, then `lab supply show <id>` for lot locations and balances. Use `lab supply list --low` for low stock. The CLI shows the mirror's freshness. Edit inventory in the portal's Supply Rack and click Save. |
| Do we already have a tool for this? | Before building or installing one, use `lab tool find "<purpose>"` for its path, invocation and environment. Register a new working tool with `lab tool add`. |
| Should I acquire this dataset? | Check `lab data check <accession>` or `lab data find "<keywords>"` first. Use `lab data add` or `lab data update` to record what you acquired and where it lives. |
| What did a paper actually report? | `lab lit find "<topic or title>"`, then `lab lit grep <id> '<pattern>'` to verify the passage. |
| What do we know, and where does this result belong? | `lab claim find "<topic>"` checks current conclusions. `lab aim tree --compact` and `lab aim show <id>` locate the aim and evidence. See `lab help knowledge` for logging results, experiment cards and proposed aim changes. |
| Who is working on this? Is there a message, task or deadline? | `lab who` lists agents. `lab inbox` counts unread messages and `lab read` opens them. Use `lab task`, `lab meeting list`, `lab cal list` or `lab board` for work, meetings, dates or announcements respectively. |
| Am I submitting a job or checking the lab node? | For each Slurm submission, including arrays and wrappers, pass `--comment="lab-agent:$(lab name)"` to `sbatch` so the portal can identify the submitting agent. Use `lab node status` to check the allocation. |

For a fresh or disconnected session that needs its identity and wiring checked, use `lab-setup`.
