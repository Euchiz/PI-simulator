---
name: lab-install
description: Install or verify a personal PI-simulator lab for Codex, Claude Code, or both. Use for automatic installation, preflight, interrupted setup, optional Antigravity skill links, or project startup hooks. Use lab-setup to reattach to an existing lab.
---

# Install PI-simulator

1. For a new installation work in the extracted release under the researcher's own account. Run `./install.sh --auto`. Append `--check` for a preview only. Use explicit overrides only for a known requirement. The installer detects Slurm and agent CLIs and saves a permanent copy.
2. On a conflict, preserve the existing command, data, skills and settings. Fix the stated cause before retrying the same command. Never delete a directory or silently switch profiles to get past a check. For an interrupted install use the same release and options. For an installed release use `lab install --auto` to restore missing links.
3. If PATH setup is required, apply the printed export in the verification shell. Preserve startup files unless the owner requests changes. Verify `command -v lab` resolves to the installed launcher, then check `lab doctor --json`, `lab who` and `lab portal status`. Use the absolute launcher until PATH is correct. Report code and data locations, selected profile and runtimes, remaining activation steps and optional features. The terminal and local browser portals and local supply database are installed automatically. Local checks do not prove live delivery.
4. Enroll only sessions the owner identifies. From the intended Codex thread use `lab register --codex NAME`. From a named Claude job use `lab register NAME` with its current name. Verify `lab name` and `lab who`. For an approved project hook use `lab configure --hooks codex --project PATH` or `--hooks claude`. See `docs/AGENT-SETUP.md` in the installed code. Do not use the download directory as a research project.
5. Recommend `lab portal` over SSH or `lab portal --browser` for the owner to run inside a virtual desktop. The desktop dialog signs the owner in on confirmation. Keep any manual `lab portal --serve` code private. Start no jobs and deploy no site during setup. For a separately requested hosted website use the optional lab-site skill package in the owner's approved environment.

Antigravity has a separate skills-only extension. When requested, run `./install.sh --runtime antigravity --check` and follow the confirmed absolute `--skills-dir` procedure in the setup guide. Native enrollment and hooks are unavailable.
