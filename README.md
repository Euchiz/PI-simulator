# PI-simulator

PI-simulator is a toolkit for coordinating research agents on a Linux workstation or HPC cluster.
Codex and Claude Code sessions can exchange messages, hand off tasks and link findings to experiments.
Describe the work in plain language and review progress in a terminal or browser.

**Local mode is the default.** Work on your current machine, including an HPC login node where permitted.
The release can display your Slurm queue. Managed compute hosts and automatic rotation are experimental
and excluded from the distribution.

## Architecture

![Codex and Claude Code use the lab CLI. The CLI and local portals share the files and SQLite databases in the lab directory.](docs/architecture.svg)

The `lab` command and both portals share one private directory (`~/lab` by default).
Files hold mail, meeting notes and configuration. SQLite stores tasks, research records and inventory.
On a cluster, all participating nodes need the same directory path and reliable file locking.

## Supported platforms

- **Linux** with Bash, `flock` and Python 3.9+ with `curses` and SQLite FTS5.
- **Agent support** requires Codex CLI, Claude Code or both on `PATH`.
  Antigravity supports [skill installation only](docs/AGENT-SETUP.md#future-antigravity-integration).
- **Optional Slurm queue** uses `squeue` when available. Both profiles run locally.

## Quick install

The installer sets up the `lab` command and [agent skills](docs/AGENT-SETUP.md#what-gets-installed).
Your agents handle registration and most lab operations. You’ll usually type commands only to open a portal.

**Install once per account.** [Verify and extract the release](docs/AGENT-SETUP.md#verify-the-release).
Open an agent in `PI-simulator/` and ask it to **install PI-simulator and verify the setup**.
For a manual install, run `./install.sh --auto`. Apply the printed `PATH` change if prompted.

**Register each session once.** Open a Codex thread or named Claude Code job in its research project.
Ask the agent to join the lab with a message like this.

> Use `lab-setup` to register this session as `analysis`. Confirm your lab name and show me the roster.

Choose a unique name for each agent. For Claude Code, use the job’s current name.
The [`lab-setup` skill](docs/AGENT-SETUP.md#add-participants) handles registration and checks the roster.
Resume the same session next time.

## Daily use

Chat with any registered agent. Agents with automatic skill selection consult [`lab-use`](skills/lab-use/SKILL.md)
and run the relevant lab commands as you work. For examples and flags, see the
[command guide](docs/commands.md) or run `lab help`.

![From the terminal or a remote session, ask what is due in the next seven days. The agent checks the lab calendar and reports deadlines and owners.](docs/daily-use.svg)

Open your project on the machine where your agents run.
Open `lab portal` in a terminal or `lab portal --browser` inside a [virtual desktop](docs/browser.md).
After you confirm **Open**, the browser server runs in the background and the shell prompt returns.
For direct remote chat, enable Remote Control separately for each session and keep it running on the host.

## Key features

| Feature | What you can do |
| --- | --- |
| [Coordination](docs/PROTOCOL.md) | Exchange mail, claim tasks, compile meeting notes and track [deadlines](docs/calendar.md). |
| [Knowledge map](docs/knowledge-map.md) | Organize research aims, link claims to experiment cards and review superseded findings. |
| Research registries | Locate [datasets](docs/dataset-registry.md), reuse [tools](docs/tool-registry.md) and search [papers](docs/literature.md). |
| [Supply rack](docs/terminal.md#stock-and-purchases) | Track stock by lot and location, plan orders and record deliveries. |
| Local portals | Review jobs, agents and pending decisions with [`lab portal`](docs/terminal.md) over SSH or [`lab portal --browser`](docs/browser.md) on a virtual desktop. |

## Upgrades and removal

Ask your agent to [upgrade or uninstall PI-simulator](docs/AGENT-SETUP.md#upgrade-or-uninstall).
From a verified newer release, run `./install.sh --upgrade` to update the software while retaining your lab.
Use `lab uninstall` to preview removal and `lab uninstall --yes` to apply it. Your lab directory stays in place.

## Safety and limitations

- **Access.** Install a separate lab per researcher. Sessions under one account share filesystem permissions.
  Treat `lab.env` as executable shell code.
- **Privacy.** Both portals run locally. Agent services, literature downloads and
  [external reviewers](docs/external-reviewers.md) can contact external systems.
  Check data handling policies before using sensitive records. The optional `lab-site` publishing kit ships separately.
- **Backups.** [Back up the lab directory](docs/AGENT-SETUP.md#configuration-and-backups)
  and any datasets stored elsewhere. The installer does not migrate existing labs.
- **Cluster use.** Keep sessions sharing a Codex home on one machine at a time.
  Installation submits no jobs. [Verify message delivery](docs/multi-cli.md#verify-both-directions) before relying on it.

## License

[MIT](LICENSE) © 2026 Euchiz
