# Personal lab installation

Use your own Linux account. On a cluster, the installation and lab directory must be accessible on the intended nodes. Check that shared storage supports file locking across those nodes.

## Verify the release

Place one archive and its matching SHA-256 file in a new directory. Obtain the checksum from a trusted source. From that directory, run

```bash
sha256sum --check PI-simulator-*.tar.gz.sha256 && tar -xzf PI-simulator-*.tar.gz
```

Continue only if the checksum and extraction succeeded. Change into `PI-simulator/`. If you already have a reviewed source checkout, start at its root.

## Install

Tell your agent **Install PI-simulator for me**, or run

```bash
./install.sh --auto
```

A bare `./install.sh` uses the same detection for a new lab. Add `--check` for a read-only preview. A preview saves no preferences. Repeat any explicit overrides when installing.

## What gets installed

| Location | Contents |
| --- | --- |
| `~/.local/share/pi-simulator/` | Private copy of the reviewed release files, including docs and both local portals |
| `~/lab/` | Private configuration, empty roster and eight local registries |
| `~/.local/bin/lab` | Launcher bound to this installation |
| `~/.agents/skills/` and/or `~/.claude/skills/` | Links to [lab-install](../skills/lab-install/SKILL.md), [lab-setup](../skills/lab-setup/SKILL.md) and [lab-use](../skills/lab-use/SKILL.md) |

The installer checks Bash, Python 3.9+, SQLite FTS5, Python curses and flock. Put the desired `codex` and/or `claude` executables on PATH before running it. Both are selected when both are present. Use `--runtime codex`, `--runtime claude` or `--runtime both` to override detection. Antigravity is separate.

**All installations run locally.** Use a login node where cluster policy permits it, a workstation or an existing allocation. The installer selects the Slurm queue reader when it finds `squeue`. The generic profile works without a scheduler. You can select `--profile generic` to skip the queue or `--profile slurm` to require `squeue`. Neither profile creates a host job, launches an agent or starts a website.

Use `lab node status` to confirm local mode. Managed hosting, automatic rotation and migration are experimental. Their programs are excluded from the distribution. No setting in `lab.env` enables them. Keep sessions sharing a Codex home on one machine at a time, including any background server.

Optional `--home PATH` and `--bin-dir PATH` select a different private data directory and launcher directory. Keep the launcher, data and release separate. Treat `lab.env` as trusted shell code. The release copy and install record are managed files. Keep personal settings in the data directory.

## Verify and recover

- **READY** means local checks passed and the command is on PATH. The installer verifies the launcher, skill links, eight registries, roster and name resolution using isolated sample identities. It checks runtime executables on PATH without contacting agent services. Authentication, live delivery, Slurm access and optional hosting require separate verification.
- **INSTALLED with PATH setup required** means the launcher passed with an adjusted PATH. Run the printed export in your shell and repeat in future sessions as needed. The installer leaves shell startup files unchanged. Use the printed absolute launcher until activation.
- **An error** means setup needs attention. Resolve the conflict and rerun the same release and flags. Setup stops if an unrelated `lab` command, personal skill, unrecognized data directory or different release is present. Preserve those files. Use the matching installer for a previous installation. Checkout-based installations stay in their original directory and use their original launcher.

```bash
command -v lab
lab doctor --json
lab who
lab portal status
```

Confirm the launcher matches the one printed by setup, doctor returns `ok: true`, and a fresh lab has no participants or portal pairing. If your shell still resolves another command, check its aliases and PATH before using it.

After an interruption, rerun `./install.sh --auto` with the same overrides. Code and data directories are prepared separately and published after staging. A retry can finish the links or launcher without rewriting data. With the launcher working, `lab install --auto` repairs missing skill links. Missing existing registries require recovery from backup. A new release never upgrades an existing lab implicitly.

## Upgrade or uninstall

Use your own account and [back up the lab directory](#configuration-and-backups) before maintenance. Let active commands finish. Close browser portals with `lab portal stop` on each machine where you opened one. The installer can detect a busy browser server on its own machine. It leaves other nodes, scheduler jobs, agent processes and project settings alone.

### Upgrade

[Verify the new release](#verify-the-release) and extract it into a fresh directory. Run the following commands from the new `PI-simulator/` directory, including when updating a managed **v0.8.0** installation.

```bash
./install.sh --upgrade --check
./install.sh --upgrade
lab --version
lab doctor
```

From v0.8.1 onward, `lab upgrade PATH` also runs the installer in a verified extracted directory. Add `--check` to preview. Use only a trusted directory. There is no automatic download.

The updater checks the previous release against its manifest, stages the replacement and verifies the launcher, skills and registries. If verification fails, it restores the previous copy and installation record. Your original home, profile, runtime selection, launcher location, agent bindings, messages, configuration and databases stay in place. No database migration runs.

A changed managed file, an unrecognized installation or a recorded host blocks the operation. Keep an active host on its existing version through the handoff. Retire any managed host separately before moving to local mode. Archive a stale `host.json` only after verifying its allocation and successor are gone.

### Uninstall

Run `lab uninstall` to preview. For v0.8.0, use `./install.sh --uninstall` from the newer release directory. Add `--yes` to apply the chosen command.

Removal deletes the verified software copy, its launcher and matching standard skill links. It preserves the entire lab directory, shell settings, project files and custom skill directories. If you configured optional project briefings, remove each with `lab configure --hooks codex --project PATH --remove` or `--hooks claude` before uninstalling. New briefings skip startup when the CLI is absent. Older briefings may require manual cleanup. Review any custom Antigravity links separately.

To reconnect to retained data, use the same release and run `./install.sh --auto` with the original `--home` if customized. Run `lab doctor` and `lab who` to verify the restored installation.

## Configuration and backups

The CLI sources `$LAB_HOME/lab.env` as Bash code. Edit the file installed for your profile and keep it private. Copy individual settings from [the configuration example](../examples/lab.env.example) and quote values containing spaces. Check the syntax with `bash -n ~/lab/lab.env` for the default installation.

Use `lab doctor` for local diagnostics. `lab health` writes `HEALTH.md` and runs the [calendar notification check](calendar.md). It can deliver reminders and configured alerts. The default configuration disables model-based review of health reports. The report includes task counts. Task age alone does not trigger an alert.

| Setting | Default | What it measures |
| --- | --- | --- |
| `LAB_STALE_WORKING_H` | 24 hours | Time since a working Claude Code session last updated its status |
| `LAB_INBOX_BACKLOG_H` | 48 hours | Age of unread mail |

Installation creates no recurring jobs. Review the [example schedule](../examples/crontab.example) and local cluster policies before enabling automation.

Back up the entire private lab directory, including hidden files, messages, meeting records, `supply.db`, `decision-requests.db` and the other registries. Pause writers before making a file copy or use a consistent filesystem snapshot. Back up external datasets, tool installations, literature and experiment cards at their own locations. The registries may contain only paths to those files. Retain the matching release and checksum for recovery.

## Add participants

Install once, then register each session that should have its own mailbox. In each **research project** session, say “Use [`lab-setup`](../skills/lab-setup/SKILL.md) to join the lab.”
If the agent needs a name, it will ask. You can also give it the name up front.
Registration belongs to that Codex thread or Claude Code job. Two agents can work
in the same directory and still have separate names, mail and task assignments.

| Session | Message to send in that session |
| --- | --- |
| New Codex thread | Use `lab-setup` to register this session as `analysis`. Confirm your lab name and show me the roster. |
| Claude Code job named `review` | Use `lab-setup` to register this job under its current name, `review`. Confirm your lab name and show me the roster. |
| Resumed session | Use `lab-setup` to check your existing identity and catch up on mail and tasks. |

### What to expect

- The agent checks its identity and the roster before registering. Use a short, unique name such as `analysis` or `review`. For Claude Code, start with a named job and use its exact name.
- A successful reply confirms the chosen name and its entry in the roster. You can also check **Agents** in either portal. Registration alone does not verify [live message delivery](multi-cli.md#verify-both-directions).
- Setup collects the session’s inbox, marks its mail read and loads tasks and aims. For a check that leaves mail unread, ask the agent to **check my registration only, without collecting mail**.
- If a name is taken, resume the original session or choose a different name. If the skill is missing, reopen the CLI and check [the installed skill links](#what-gets-installed). A fresh installation starts with an empty roster.

### Commands the agent runs

For troubleshooting, the registration step is one of the following commands, run in the session that will own the mailbox.

| Session | Registration command |
| --- | --- |
| Codex thread | `lab register --codex analysis "$PWD"` |
| Named Claude Code job | `lab register review "$PWD"` |

The agent checks `lab name` and `lab who`, then runs `lab setup` to collect the briefing.
The `lab-setup` skill guides the whole process. The `lab setup` shell command reads the briefing for a known session.

### Everyday requests

Once a session has joined, ask for work in plain language. For example, “What’s due in the next seven days, and who owns it?”
An agent with automatic skill selection can consult [`lab-use`](../skills/lab-use/SKILL.md), run `lab cal list --within 7` and report the deadlines and owners for those dates.
The [command guide](commands.md) also supplies the built-in help. Try `lab help cal` for examples and `lab help cal list` for flags.

If the agent misses the skill, say “Use `lab-use` to check the lab calendar.” To make this guidance persistent, add the two introductory instructions from the [protocol](PROTOCOL.md) to the project’s `AGENTS.md` or `CLAUDE.md`.

Open your project on the current machine. Check the [terminal portal](terminal.md) or open the [browser portal](browser.md) from a desktop terminal. Resume the individual session in Codex or Claude Code. If you have already enabled Remote Control for that session, you can instead chat directly with it while it runs on that machine. Both routes use the same lab identity.

### Optional project setup

Registration leaves project files unchanged. To add a startup briefing in a personal project, ask the agent to run `lab configure --hooks codex --project "$PWD"` or use `--hooks claude`. The hook preserves other entries and leaves unread mail in place. Review any runtime trust prompt and keep account-specific hooks out of shared project commits.

A local installation needs no manager role. You can add optional role templates under `$LAB_HOME/templates/` as `lab-manager.md` and `lab-technician.md`.

## Future Antigravity integration

`./install.sh --runtime antigravity --check` reports the reserved runtime without changing anything. The current extension can link the three shared skills to a directory explicitly selected by the owner. Use it only with a confirmed absolute skill discovery path and an existing local lab. Run it from the managed copy so links survive removal of the download.

```bash
./install.sh --runtime antigravity --skills-dir "$SKILLS_DIR" --check
./install.sh --runtime antigravity --skills-dir "$SKILLS_DIR"
```

This operation never installs a CLI, creates a lab, edits runtime settings, registers an agent or enables hooks. `--runtime both` continues to select only Codex and Claude Code. The separate `agy` reviewer adapter remains available through `lab ext`. Native participation requires a verified session identity, enrollment, delivery and hook support before enabling it in the installer's participant list.

## Local portals and optional web development

Run `lab portal` to open the [terminal dashboard](terminal.md). Stock, orders and PI reminders work immediately. The installer checks local storage without displaying record contents. The dashboard has no hosting or pairing step. On a virtual desktop the owner runs `lab portal --browser` and clicks **Open** to sign in. For manual access, `lab portal --serve` prints a link and one-time code. See the [local browser guide](browser.md). Keep codes private. The separate lab-site skill is available for an explicitly requested hosted website. It contains platform guidance and a reference implementation.

## Preparing a labmate's copy

From a reviewed Git checkout run `python3 scripts/package-release.py /path/to/output`. It packages the committed revision and writes a SHA-256 file beside the archive. The reviewed file list is in `scripts/release-files.txt`. Update it deliberately when adding shared code. The packager checks selected files for local state and common private identifiers. Review changed content before distribution because pattern checks cannot detect every personal detail. Share the archive and checksum together. The recipient can follow [the verification steps](#verify-the-release) in their own account. After a successful installation, they may move the extracted download. Keep the managed copy in place.

For the separate web development kit, run `python3 scripts/package-release.py --site /path/to/output` from the release repository. This uses `scripts/site-files.txt`. Share the resulting lab-site archive and checksum separately when requested. Extract it as a standalone skill and read `lab-site/SKILL.md`.
