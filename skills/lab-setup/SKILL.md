---
name: lab-setup
description: Register this Codex thread or named Claude Code job in an installed PI-simulator lab, reconnect after a restart or host rotation, or check lab identity, mail and health. Use when asked to join the lab, register an agent, run lab-setup or check an existing registration. Use lab-install for first installation.
---

# Join or reconnect to a lab

Work inside the session that will own the mailbox. Use its research project directory.
A request to check registration only is read-only. Skip registration and mail collection for that request.

1. **Check identity.** Run `command -v lab`, `lab name` and `lab who` separately. An unregistered session normally returns a nonzero status from `lab name`. If the expected identity is already present, keep it. If it differs from the requested name or another session owns the name, stop and ask the user how to proceed. Never replace a binding to recover a session.
2. **Register once.** For a new participant, use the name the user assigned to this session. Ask if it is unclear. From the intended Codex thread, run `lab register --codex NAME "$PWD"`. From a named Claude Code job, run `lab register NAME "$PWD"` using the job’s current name. Substitute the actual name and use only the matching command. Use the research project path. Do not register on behalf of another session.
3. **Verify.** Confirm that `lab name` returns the expected mailbox and `lab who` lists it without a collision. If either check fails, report the problem before collecting mail. For a read-only request, report the identity and roster result and stop here.
4. **Collect the briefing.** Run `lab setup` for the verified session. It reads and marks this session’s mail, lists its tasks and loads the aims tree. On a later lab mail nudge use `lab read --notice`. If already collected, continue quietly.
5. **Report readiness.** Check `lab doctor` and `lab portal status`. For a managed host check `lab node status`. Keep a shared-home Codex daemon on the active host. The owner enters it with `lab node enter` from the login node. Confirm the mailbox and roster result, summarize actionable failures and show the roster if requested.

For subsequent lab requests, consult `lab-use` and run the relevant commands in this session. Tag Slurm submissions with `--comment="lab-agent:$(lab name)"` after verifying identity. Follow the user’s instructions about resuming work.
