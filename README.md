# PI-simulator

PI-simulator is a toolkit for coordinating research agents on a Linux workstation or HPC cluster.
Codex and Claude Code sessions can exchange messages, hand off tasks and link findings to experiments.
You can review progress and manage lab records from a terminal or browser.

## Architecture

![Codex and Claude Code use the lab CLI. The CLI and local portals share the files and SQLite databases in the lab directory.](docs/architecture.svg)

The `lab` command and both portals share one private directory (`~/lab` by default).
Files hold mail, meeting notes and configuration. SQLite stores tasks, research records and inventory.
On a cluster, all participating nodes need the same directory path and reliable file locking.

## Supported platforms

- **Linux** with Bash, `flock` and Python 3.9+ with `curses` and SQLite FTS5.
- **Agent support** requires Codex CLI, Claude Code or both on `PATH`.
  Antigravity supports [skill installation only](docs/AGENT-SETUP.md#future-antigravity-integration).
- The optional **Slurm profile** requires `sbatch`, `squeue` and `srun`.
  The generic profile runs without a scheduler.

## Quick install

For a new lab, [verify and extract the release](docs/AGENT-SETUP.md#verify-the-release).
From `PI-simulator/`, ask your agent to install PI-simulator or run the command below.
For a preview, use `./install.sh --auto --check` first.

```bash
./install.sh --auto
```

Setup detects the agent CLIs and scheduler, installs
`~/.local/bin/lab` and links the [agent skills](docs/AGENT-SETUP.md#what-gets-installed).
Apply the printed `PATH` command if prompted, then verify the installation.

```bash
lab doctor
lab who
lab portal status
```

A new lab has an empty roster. [Register each session](docs/AGENT-SETUP.md#add-participants)
from its own thread or job. Run `lab help` for the command index.

## Key features

| Feature | What you can do |
| --- | --- |
| [Coordination](docs/PROTOCOL.md) | Exchange mail, claim tasks, compile meeting notes and track [deadlines](docs/calendar.md). |
| [Knowledge map](docs/knowledge-map.md) | Organize research aims, link claims to experiment cards and review superseded findings. |
| Research registries | Locate [datasets](docs/dataset-registry.md), reuse [tools](docs/tool-registry.md) and search [papers](docs/literature.md). |
| [Supply rack](docs/terminal.md#stock-and-purchases) | Track stock by lot and location, plan orders and record deliveries. |
| Local portals | Review jobs, agents and pending decisions with [`lab portal`](docs/terminal.md) over SSH or [`lab portal --browser`](docs/browser.md) on a virtual desktop. |

## Safety and limitations

- **Access.** Install a separate lab per researcher. Sessions under one account share filesystem permissions.
  Treat `lab.env` as executable shell code.
- **Privacy.** Both portals run locally. Agent services, literature downloads and
  [external reviewers](docs/external-reviewers.md) can contact external systems.
  Check data handling policies before using sensitive records. The optional `lab-site` publishing kit ships separately.
- **Backups.** [Back up the lab directory](docs/AGENT-SETUP.md#configuration-and-backups)
  and any datasets stored elsewhere. The installer does not migrate existing labs.
- **Cluster use.** Installation submits no jobs. [Slurm host rotation](docs/compute-node-mode.md)
  is experimental. Verify [message delivery](docs/multi-cli.md#verify-both-directions) and supervise the first handoff.

## License

[MIT](LICENSE) © 2026 Euchiz
