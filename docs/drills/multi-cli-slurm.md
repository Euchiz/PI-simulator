# Drill: mixed Codex + Claude lab across a Slurm rotation

The isolated rollout ran successfully across two Slurm allocations. It verified cross-node Codex mail, a Claude acknowledgment, Claude session migration, Codex thread reconnection with its original context, and delivery of mail queued during the handoff. The successor's health check also reported an intentional daemon stop and issued a notice signed `lab-health`.

The run used a separate compute node for the sender. Mobile or desktop reconnection and a login-node sender were outside that run. Use the checklist below for a repeat drill.

## What it must prove

1. The host job starts the Codex app-server, and its daemon shows `running` in `lab health`.
2. Claude → Codex mail wakes the thread when sent from (a) a login node and (b) a third compute
   node, because the host job dispatches it, not the sender.
3. Codex → Claude mail reaches a disposable Claude pilot and wakes it.
4. A host job submitted from a shell that carries a Codex identity still signs its scheduled
   notices as `lab-health` / `lab-cal`, never as the Codex thread.
5. Rotation: the predecessor drains (`.paused-<job>`), the successor starts the daemon, and mail
   sent during the gap is dispatched by the successor (`.codex-wakes/<key>` shows the new job).
6. `lab who` still marks a stopped Claude pilot stale, and `lab send` refuses it without `--force`
   (regression check for review item H1).
7. `lab health` flags a stopped daemon on the host and stays quiet during the drain (item M2b).

## Isolation: hard requirements before anything is submitted

| shared thing | risk | requirement |
|---|---|---|
| Claude session list (`claude agents --all`) | The account can include unrelated sessions on the same node or in another allocation | Register each `drill-*` pilot in the sandbox roster. Migration checks the roster and the predecessor allocation independently, then rechecks a live session just before stopping it |
| `LAB_HOME` | the drill writes rosters, markers, inboxes and health reports | its own lab under `/scr1/users/zouy1/claude_tmp/multicli-drill/lab`, initialised with `lab init` |
| the deployed CLI | testing a moving worktree | copy `bin/` from ONE pinned commit into the sandbox (`$LAB_HOME/bin`), so the drill tests exactly what would be merged |
| Codex state and daemon endpoint | the drill daemon must not touch the real app-server or its threads | codex-framework's side: its own Codex home and socket, and disposable threads bound only in the sandbox |
| Claude job records (`~/.claude/jobs`) | a pilot Claude session is visible to the live roster, which reads job records globally | name pilots `drill-*`; after the drill they show as stale rows in the live `lab who` until archived. Acceptable, or archive them in teardown |
| scheduled jobs inside the sandbox host job | `lab-daily` can call a headless judge or deliver to a configured recipient | Set `LAB_JUDGE=0` for ordinary drill work. For the alert test, use a disposable judge and choose a sandbox recipient explicitly |

## Resources (to confirm with Zac)

| job | count | size | time |
|---|---|---|---|
| sandbox host job | 2 (predecessor + successor, overlapping ~10 min at rotation) | 6 CPU, 16 GB, defq | 2:30:00 each |
| third-node sender | 1 | 1 CPU, 1 GB | 0:10:00 |

Trigger the handoff with `scancel --signal=USR1 --batch <sandbox predecessor job>` (the same signal
Slurm sends at T-warn). Once the pilots have checkpointed and the successor is waiting, end the
recorded sandbox predecessor. Verify both job IDs in the sandbox migration manifest before acting.
The successor waits until Slurm confirms the predecessor is gone.

## Steps (Slurm and Claude side; codex-framework drives the Codex side)

For a pilot launched from another Slurm allocation, set step memory explicitly and use `--cpu-bind=none` if the caller's CPU binding cannot apply on the target node. The verified drill used `--overlap --cpus-per-task=1 --mem=1G --cpu-bind=none`.

0. **Prepare:** `lab init` the sandbox; copy the pinned `bin/`; write the sandbox `lab.env`:
   `LAB_HOST_CODEX=1`, `LAB_CODEX_HOST_BIN=<absolute path, daemon version>`, `LAB_CLAUDE_REMOTE_WAKE=1`,
   `LAB_HOST_TIME=2:30:00`, `LAB_HOST_CPUS=6`, `LAB_HOST_MEM=16G`. Bind the Codex pilot
   (Codex side). Start the Claude pilot `drill-claude` with `LAB_HOME` set to the sandbox.
1. **Host job up**, submitted from a shell with `CODEX_THREAD_ID` set (covers check 4):
   `LAB_HOME=<sandbox> <sandbox>/bin/lab node start`. Pass: `host.json` written, and the sandbox
   `lab health` section reads `running`.
2. **Claude → Codex from the login node:** `lab send <codex pilot> …`. Pass within 2 ticks:
   `.codex-wakes/<key>` lists the file with the sandbox job id, and the Codex pilot replies.
3. **Claude → Codex from a third node:** an sbatch job (1 CPU, 10 min) running the same send.
   Same pass condition.
4. **Codex → Claude:** the Codex pilot sends to `drill-claude`. Pass: the pilot is woken and its
   `lab read` shows the mail.
5. **Scheduled notice signature:** the first host tick after 08:00 runs `lab-daily`. Pass: the mail
   it sends is `from: lab-health`.
6. **Rotation:** signal the host job. Pass: `.paused-<old job>` appears; a send during the gap stays
   queued; the successor starts the daemon and dispatches that mail; `lab health` stays quiet
   during the drain and is clean after.
7. **Health flag:** Codex side stops the drill daemon on the successor node. Pass: the next
   `lab health` flags it.
8. **Stale pilot:** stop `drill-claude`. Pass: `lab who` shows it stale and `lab send` refuses it.
9. **Teardown:** `scancel` the sandbox jobs and stop the pilots. Keep the sandbox directory as the
   record; deleting it needs Zac's yes.

Record every pass or fail with its evidence (command output, file contents) in
`<sandbox>/DRILL-LOG.md`.
