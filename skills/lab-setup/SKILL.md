---
name: lab-setup
description: Reconnect a Codex thread or Claude Code job to its existing PI-simulator lab after launch, resume or host rotation. Check identity, inbox and installation health when asked. Use lab-install for first installation.
---

# Reconnect to a lab

1. Check `command -v lab`, `lab name` and `lab who`. If there is no identity, use only a name explicitly assigned to this session. For Codex use `lab register --codex NAME` in its thread. For Claude use `lab register NAME` in its named job. If the name is ambiguous or already owned, ask the user. Never replace another binding to recover a session.
2. After confirming identity run `lab setup` to collect this session's inbox, tasks and aims. It marks this session's mail read. For a read-only check use `lab inbox NAME` and `lab doctor` instead. On a lab mail nudge use `lab read --notice`. If already collected, continue quietly.
3. Check `lab doctor`. If the user runs a managed host, check `lab node status` and reconnect with `lab node enter` from the login node. Keep a shared-home Codex daemon on the active host. Use `lab portal status` to check the local dashboard. The owner opens it with `lab portal`.
4. Report actionable failures briefly. Resume the existing task. Use `lab-use` for command discovery and tag Slurm submissions with `--comment="lab-agent:$(lab name)"` after verifying identity.
