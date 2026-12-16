# Run Codex and Claude Code in one lab

Both CLIs share `LAB_HOME`, including inboxes, tasks, calendar, claims and research registries. A Codex participant runs in a regular Codex thread and signs lab commands with its bound lab name. The read-only `lab ext codex` reviewer uses its own adapter and mailbox.

## Add a Codex participant

Run these commands from the Codex thread that will own the mailbox. Point `lab` at the checkout or installation you intend to run, and use the same `LAB_HOME` in both CLIs.

```bash
lab register --codex <unique-lab-name> <project-path>
lab name
lab setup
```

For a named Claude participant, run `lab register <current-name> <project-path>` in its own job. New installations restrict membership to registered jobs.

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

See the [mixed-runtime Slurm drill](drills/multi-cli-slurm.md) for the handoff procedure and the scope of its tests.

## Slurm host mode

`LAB_HOST_CODEX=1` opts into running the Codex daemon from `lab node`'s batch step. Set `LAB_CODEX_HOST_BIN` to the absolute path of the chosen Codex executable, available on both allocations. For an npm installation, use a wrapper that invokes the pinned Node executable by absolute path so the scheduled health check can run it with its restricted `PATH`. `lab node start` checks that path before submitting the job, and the successor checks it again before launching the daemon. Set `LAB_HOST_CODEX_REMOTE_CONTROL=1` if humans need to attach through Codex Remote Control. Verify the binary version and persistent state configuration on both allocations. If state is on NFS, confirm its SQLite journal mode and cross-client locking before use.

Senders anywhere on the shared filesystem record mail in the inbox. The lab host checks bound Codex inboxes about once a minute and queues wakes locally. The predecessor pauses dispatch during rotation. The successor waits for the existing Slurm handoff and then starts the daemon and wakes threads with unread mail. Threads without unread mail can be opened by the human as needed.

For the first rotation, checkpoint each pilot agent's next action, working directory and independently submitted Slurm job IDs on shared storage. Send a message from a login node during the handoff, confirm there is one consuming thread on the successor, and test a human reconnect. Claude's existing migration commands handle Claude session shutdown and resume. Codex turn checkpointing and human reconnect need verification on the actual cluster before unattended use.
