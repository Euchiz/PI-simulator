---
name: lab-setup
description: Wire this session into the shared lab and verify the wiring is actually working — resolve/repair its lab identity, consume its inbox, load the aims tree, and self-check the lab system for drift, dead watchers, broken pointers and stalled queues. Use when a session starts blank or was force-stopped/restarted, or when asked to "set up the lab system", "re-setup", "self-check", "check the lab wiring", or "am I connected". Reports state only — it never proposes what to work on.
---

# lab-setup

Get a session properly attached to the lab, then prove it is attached.

**The problem this solves:** SessionStart already injects the aims tree, so a restarted session *looks*
oriented. But two things it cannot do are exactly the two that break silently — a session whose job
came back without its name has **no identity** (its `lab read` fails and its mail piles up unread), and
its inbox is never read mid-session unless it runs `lab read`. Both failures are invisible: the session
feels fine and simply stops hearing from anyone.

## 1. Gather + repair identity

Run `~/lab/bin/lab setup`. It prints identity, inbox, your tasks, unclaimed tasks, and the aims tree.

If it reports **no lab identity**, fix it before anything else — everything downstream is scoped to the
name:

- Infer the intended name: check `~/lab/bin/lab who` for a roster entry whose job is gone, and compare
  against the working directory and what this session has been doing.
- If it is obvious (one stale entry matching this project), claim it: `~/lab/bin/lab setup <name>`.
- If it is ambiguous, **ask the user which name this session owns** — guessing wrong steals another
  session's inbox, which is worse than asking.

### Slurm job attribution

For every Slurm job you submit, including arrays, pass `--comment="lab-agent:$(lab name)"` to `sbatch` so the queue dashboard can show your lab identity. For example, after confirming your identity above:

```bash
sbatch --comment="lab-agent:$(lab name)" job.sh
```

If a wrapper submits the job, pass the comment through to its `sbatch` call. Expand the name in the submitting shell. Slurm reads `#SBATCH` directives literally.

## 2. Live delivery — nothing to arm

Mail lands in the lab inbox. When you receive a lab mail nudge, run `~/lab/bin/lab read`.
After `lab send` or `lab broadcast`, issue every `SendMessage` call that the command prints.
The lab routes Codex wake-ups automatically. An unread recipient's wake-up can be retried with `lab wake <name>`.

## 3. Self-check the lab system

Report anything that fails; stay quiet about what passes.

| check | command | what is wrong if it fails |
|---|---|---|
| identity resolves | `lab name` | mail is queuing into nobody's inbox |
| deployed CLI matches its release source | `cd ~/PI-simulator && git status -sb \| head -1`, then `for f in bin/*; do [ -f "$f" ] && cmp -s "$f" ~/lab/bin/$(basename "$f") || printf '%s\n' "$f"; done` | report the mismatches to the lab operator for deployment review |
| scheduled work is running | `lab node status`, then `ls ~/lab/.host-cron/ \| grep "$(date +%F)"` | daily maintenance, the registries and the meeting cadence ride the **host job**, not cron — compute nodes have no crond. Today's stamps missing + host job down = nothing is refreshing. **Do NOT check `crontab` for maint entries — they were deliberately removed** |
| external reviewers | `lab ext` | codex/agy down. Their keepalive is cron on a **login node**, so this cannot be fixed from the host job — it needs someone on a login node |
| registries reachable | `lab claim find x >/dev/null; lab data list \| head -1; lab tool list \| head -1; lab lit list \| head -1` | a DB is locked or corrupt |
| card pointers resolve | `lab know maint 2>&1 \| grep -i 'card audit'` | a claim points at a card file that is gone |
| approvals not stalled | `lab aim pending` | tree edits are waiting on Zac and nobody noticed |
| backfill queue | `lab claim review --no-card` | holds-results with no card and no waiver |

Do **not** run broad filesystem scans as part of this — the registries are the index, and walking NFS
from the login node is forbidden (`find` on a big mount once degraded the node for 26 hours).

## 4. Report state — and nothing else

Close with a few lines of fact:

- who this session is, and whether delivery is live
- anything the self-check flagged, most-actionable first
- what is waiting: unread mail, tasks tagged to this session, pending approvals

**Do not propose what to work on, and do not steer the conversation.** This skill re-attaches
plumbing; it does not set an agenda. A session is often restarted *mid-task*, and an unprompted
"here are three things you could do" pulls the thread off whatever the transcript was actually doing
— the restart should be invisible, not a fresh start. Report the state, then **pick up exactly where
the conversation left off**; if the user asked for something before the restart, that request still
stands. If there is genuinely nothing in flight, stop after the report and wait.

## Notes

- `lab read` **consumes** this session's inbox (that is correct — it is yours). Reading *another*
  session's inbox only peeks; never consume someone else's mail.
- Refresh the knowledge map with `lab map`. The **host job** regenerates it daily (not cron —
  compute nodes have no crond); stamps land in `~/lab/.host-cron/`. Regenerating the file does
  **not** update a published claude.ai artifact — that needs a republish.
- The lab runs inside a Slurm allocation that **rotates**. `lab node status` says where it lives and
  how long is left; `lab node enter` opens a shell on it. Around 8h before the walltime ends every
  session gets a TOP-PRIORITY wrap-up message — that is the rotation, not an incident.
- If this skill is invoked repeatedly in one session, step 3 is still safe to repeat; step 1
  should be a no-op once identity resolves.
