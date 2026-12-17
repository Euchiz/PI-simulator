# Run Codex and Claude Code in one lab

Both CLIs share `LAB_HOME`, including inboxes, tasks, calendar, claims and research registries. A Codex participant runs in a regular Codex thread and signs lab commands with its bound lab name. The read-only `lab ext codex` reviewer uses its own adapter and mailbox.

## Add a Codex participant

Open the thread in its project and ask it to **use `lab-setup` to register this session as `analysis` and confirm its roster entry**. Substitute a unique name for each thread. A named Claude Code job uses its current name. Both CLIs must point to the same lab. See [registration examples and commands](AGENT-SETUP.md#add-participants).

Add the [lab protocol](PROTOCOL.md) to the project's `AGENTS.md`. To show the lab briefing after launch or resume, run `lab configure --hooks codex --project "$PWD"` on an approved personal project and review its trust prompt. Ask Codex to run `lab read --notice` when it sees a lab mail nudge. The hook only presents the briefing, so unread mail remains visible until the recipient opens it.

Use `lab roster bind <name> --thread <uuid>` to bind a known thread from a shell. To retire a binding, run `lab roster unbind <name>`. Mail remains on disk. Rebind explicitly with `--replace` after stopping the former owner. If a Claude agent later takes a bound Codex name, `lab who` reports the collision and sends and owner reads are blocked until the name is unique again.

## Verify both directions

1. From Claude, `lab send <codex-name> "Pilot" "Please reply through lab mail."` Codex should receive a queued prompt, run `lab read`, and reply from its bound name.
2. For live delivery from Codex to a Claude Remote Control session, set `LAB_CLAUDE_REMOTE_WAKE=1` in the pilot environment or in `lab.env`. Use the same Claude login that owns the recipient's Remote Control session. `lab send <claude-name> "Pilot" "Please acknowledge."` writes durable mail and uses `claude -p … --cloud <id>` for the nudge when an inbound Remote Control session is known. For a stale Claude recipient, use `lab send --force` to explicitly queue mail. A Claude sender continues to use `SendMessage` for other Claude recipients when `lab` asks for it.
3. Verify with `lab inbox <name>` and an explicit reply. An accepted wake is separate from an acknowledgment. If transport is unavailable, the recipient can read its inbox on reconnect. `lab wake <name>` retries the nudge for the existing unread messages. Check the inbox first when the previous wake had an uncertain outcome.

The full message stays in the shared mailbox. Codex receives one numbered notice per unread batch. An owner read withdraws that notice through the app-server queue API if it is still pending. A notice that already started uses `lab read --notice` to recognize mail collected earlier. For queue cleanup, set `LAB_CODEX_QUEUE_PYTHON` in `lab.env` to a Python interpreter with `websockets>=14` and access to the same Codex endpoint. It defaults to `python3`. See the [Codex queue reference](https://learn.chatgpt.com/docs/developer-commands?surface=cli#codex-queue) and the [Claude follow-up command](https://code.claude.com/docs/en/claude-code-on-the-web#send-follow-ups-from-the-cli).

## Runtime compatibility

The installer checks for executables. Verify live delivery after a runtime upgrade, particularly when using background sessions, queued prompts or Remote Control. Record `codex --version` and `claude --version` for the CLIs in use when reporting problems.

These historical checks cover earlier releases. They do not establish minimum versions for the portable installer.

| Release | Recorded check |
| --- | --- |
| v0.8.0 candidate | Claude Code 2.1.339 roster check. Codex CLI 0.174.0 was present during staging. |
| v0.7.0 | Claude Code 2.1.286 cross-session messaging. |

## Local mode on an HPC cluster

Run the CLI on the machine you selected under your own account. Keep sessions sharing a Codex home and its background server on one machine at a time. A shared filesystem does not carry the running server between machines. Before switching machines, finish active work and check the original machine for background sessions. PI-simulator leaves existing sessions and Remote Control settings alone.

The Slurm profile enables local queue inspection with `squeue`. Managed allocations, automatic handoff and batch-hosted Codex are experimental and excluded from the release.
