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

With `sbatch`, `squeue` and `srun` available, setup selects Slurm. With no Slurm tools or environment indicators it selects generic. A partial scheduler installation stops setup. On a cluster with environment modules, load Slurm first or specify `--profile slurm` to require it. Use `--profile generic` for an intentionally local lab. The Slurm profile leaves partition, CPU count and memory to the scheduler and sets an initial one-day walltime. Review `~/lab/lab.env` and [host setup](multi-cli.md) before starting a host that may submit its successor. tmux is optional for detaching and reattaching. No allocation, model calls, portal deployment or real registrations occur during installation.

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

## Configuration and backups

The CLI sources `$LAB_HOME/lab.env` as Bash code. Edit the file installed for your profile and keep it private. Copy individual settings from [the configuration example](../examples/lab.env.example) and quote values containing spaces. Check the syntax with `bash -n ~/lab/lab.env` for the default installation.

Use `lab doctor` for local diagnostics. `lab health` writes `HEALTH.md` and runs the [calendar notification check](calendar.md). It can deliver reminders and configured alerts. The default configuration disables model-based review of health reports. The report includes task counts. Task age alone does not trigger an alert.

| Setting | Default | What it measures |
| --- | --- | --- |
| `LAB_STALE_WORKING_H` | 24 hours | Time since a working Claude Code session last updated its status |
| `LAB_INBOX_BACKLOG_H` | 48 hours | Age of unread mail |

Installation creates no recurring jobs. A [managed Slurm host](compute-node-mode.md) runs scheduled maintenance. For other installations, review the [example schedule](../examples/crontab.example) and local cluster policies before enabling automation.

Back up the entire private lab directory, including hidden files, messages, meeting records, `supply.db`, `decision-requests.db` and the other registries. Pause writers before making a file copy or use a consistent filesystem snapshot. Back up external datasets, tool installations, literature and experiment cards at their own locations. The registries may contain only paths to those files. Retain the matching release and checksum for recovery.

## Add participants

Run one of these commands from **each intended session** using its chosen unique mailbox name.

```bash
lab register --codex analysis "$PWD"   # in the intended Codex thread
lab register review "$PWD"            # in the Claude job named review
lab name
lab who
```

Registration leaves the project files unchanged. To add a briefing in a personal project, run `lab configure --hooks codex --project "$PWD"` or use `--hooks claude`. The hook preserves other entries, calls the exact CLI and data path, and leaves unread mail in place. Review any runtime trust prompt. Keep account-specific hooks out of shared project commits. To enable mid-session discovery, add the two guidance paragraphs from [the protocol](PROTOCOL.md) to the project's agent instructions if appropriate.

Skills appear under `~/.agents/skills` for Codex and `~/.claude/skills` for Claude. A running session may need to reopen before it discovers new skills. A local installation needs no manager role. You can add your own optional role templates under `$LAB_HOME/templates/` as `lab-manager.md` and `lab-technician.md`.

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
