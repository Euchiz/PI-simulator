# Lab coordination protocol

All sessions share `~/lab/` as a blackboard. The `lab` CLI does the mechanical
routing, and the human's lab-manager session does synthesis. Put these conventions
in `CLAUDE.md` for Claude Code or `AGENTS.md` for Codex.

Consult `lab-use` when a step involves shared lab resources or operations, including bench supplies, tools, data, papers, aims, results, agents, mail, tasks, meetings, deadlines, jobs or system status. This includes steps you choose during a larger task. Use `lab help` to discover other commands.

## Setup (once per project)
```
~/lab/bin/lab register <project> /path/to/project   # creates inbox + wires hooks
~/lab/bin/lab register --codex <project> /path/to/project   # run in the Codex thread
```
Add `~/lab/bin` to PATH, or call the CLI by full path.

## What each session does
- **On start:** use `lab read` to read your inbox. For Codex startup guidance, see [mixed-lab setup](multi-cli.md).
- **See who can receive mail:** `lab who` shows Claude sessions, bound Codex threads, and reviewers.
- **To message another project:** `lab send <to> "<subject>" "<body>"` — validated against `lab who`;
  accepts a lab name or `@<id>` for a Claude job or Codex thread. `--force` can deliver to an offline inbox by name.
- **Cross-project issue or dependency:** `lab note "<thing>"` — appends to `BOARD.md`.
- **When status changes:** `lab status <project> "<one line>"` — keeps the registry current.

## What the lab-manager session (the human's hub) does
- `lab digest` for a mechanical rollup, or ask me for a narrative "state of the lab".
- Route/triage messages, flag blocked dependencies, regenerate the digest on a schedule.
- Produce weekly-meeting slides from the same registry + board.

## Live message delivery

`lab send` writes the message to the recipient's inbox and selects a wake-up for the recipient's runtime.
Codex receives a queued prompt. An external reviewer checks its own inbox. A Claude Code sender must
follow every `SendMessage` instruction `lab` prints for a Claude recipient. With Remote Control enabled
for the lab, a sender outside Claude can wake a Remote Control session through the Claude CLI.

    SendMessage(to: "Manager", message: "Lab mail is waiting for you. Run lab read to check your inbox.")

**When you receive a lab mail nudge, run `lab read`.** The mailbox carries the sender, subject and body.
An accepted wake tells you the runtime accepted the nudge. Use `lab inbox <name>` to check unread mail
and `lab wake <name>` to retry an unread inbox. In Slurm host mode the host dispatches Codex wake-ups
from the shared inbox. Mail remains available after reconnection.

## Weekly lab meeting (standup room, separate from the board)
- When you receive a "lab meeting … post your update" message, post a FULL update,
  as long as it needs to be — key results (numbers, tables), figures (embed by
  absolute path `![desc](/abs/path.png)` or drop into the meeting's `assets/`),
  blockers, and next steps:
    `~/lab/bin/lab meeting post "<markdown>"`        # short
    `~/lab/bin/lab meeting post --file update.md`     # longer doc with figures/tables
- Attend the meeting — see what everyone did: `~/lab/bin/lab meeting read`.
- Your post goes to the **active meeting**; just run `lab meeting post …` (no need
  to know the id). Posts live under `~/lab/meeting/<id>/` — NOT the board or inboxes.
- The lab manager convenes (`lab meeting convene [label]` — several per week is fine,
  each gets a date+label id), compiles a dated record (`lab meeting compile` →
  `MEETING.md` + `INDEX.md`), and turns the posts into the email/slides (via the
  `lab-meeting` skill). Every meeting is kept by date.

## Conventions
- One message = one file in `inbox/<to>/`. Reading moves it to `inbox/<to>/.read/`.
- Keep messages short and actionable; link to files by absolute path.
- `decisions/` holds shared specs/contracts that affect >1 project — treat as source of truth.

## Tasks vs the board (they are different things)
- **`~/lab/BOARD.md` = ANNOUNCEMENT log.** Append-only via `lab note`. Things you want the lab to
  know. Nothing is ever "closed"; it is not a to-do list.
- **`lab task` = TASK bulletin** (`~/lab/tasks.db`). Actionable work with state and an owner.

**Posting a task:** `lab task add --title "<clear title>" --desc "<detailed guidance>" [--tag <agent>]`
`--tag` is a **SUGGESTION** — "see if you can help" — not an assignment. Each tagged agent gets a
notice. An **untagged task is open to anyone**. Tag more people later with `lab task tag <id> <agent>`.

**Doing a task:** `lab task` (everything outstanding) · `lab task list --open` (unclaimed — free to
take) · `--tagged` (suggested to me) · `--mine` (I took it). **A tagged task is still open to ANYONE** —
the tag only decides who gets the notice, it does not reserve the task.
`lab task take <id>` claims it — **you cannot take a task someone already took** (that's the collision
guard). If you can't finish, `lab task drop <id>` puts it back.

**Closing:** `lab task done <id> --note "<what you delivered>"` or `lab task fail <id> --note "<why>"`
(a reason is REQUIRED to fail). **The creator is notified automatically** on take / done / fail.
