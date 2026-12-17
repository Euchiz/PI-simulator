# Installing PI-simulator for a researcher

The release runs locally on the current machine. Managed Slurm hosting and migration are disabled. For an existing installation, consult `skills/lab-install/SKILL.md` and use the explicit upgrade or uninstall path only when requested. Preserve the lab directory.

For a new installation, use the researcher's own account. From the extracted release run `./install.sh --auto`. For a preview only, append `--check`. Do not install during a code review or development task. Run tests with temporary homes.

- On failure, read the specific error. Preserve existing files and installations. Retry the same release and options after fixing the cause. Never change runtime, profile, data directory or shell configuration just to bypass a conflict.
- If the installer prints `PATH setup required`, run its quoted export in the verification shell. Use the absolute launcher if shells are isolated. Do not edit startup files without permission.
- Confirm `command -v lab` resolves to the printed launcher, then run `lab doctor --json`, `lab who` and `lab portal status`. Both local portals and the supply database are included. After setup the owner can run `lab portal --browser` inside a virtual desktop and click Open to sign in. Keep manual `lab portal --serve` codes private. Report any remaining shell setup and distinguish local verification from live delivery.
- Give the owner a short first message for each intended research session, such as “Use `lab-setup` to register this session as `analysis` and confirm your roster entry.” Use a unique name per session and the current job name for Claude Code. Leave registration, project hooks, scheduler jobs and web hosting for separate requests. See `docs/AGENT-SETUP.md` and `skills/lab-install/SKILL.md` for recovery, enrollment and optional integrations.
