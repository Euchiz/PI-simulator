# Lab coordination protocol

Registered sessions in one account share `$LAB_HOME`. The `lab` CLI handles routing. Put these conventions
in `CLAUDE.md` for Claude Code or `AGENTS.md` for Codex.

Consult `lab-use` when a step involves shared lab resources or operations, including bench supplies, tools, data, papers, aims, results, agents, mail, tasks, meetings, deadlines, jobs or system status. This includes steps you choose during a larger task. Use `lab help` to discover other commands.

Ask the PI in chat for a blocking decision. Also run `lab decision "one-line question"` once for a blocking decision or requested reminder. Routine questions and updates stay in chat. The PI can clear reminders in the [terminal](terminal.md) or [browser](browser.md) portal.

## Setup (once per session)

Ask each agent to use [`lab-setup`](AGENT-SETUP.md#add-participants) in its own project session.
Give each Codex thread a unique name and use the current job name for Claude Code.
Once the agent confirms its name and roster entry, it can use `lab-use` to handle requests in plain language. The [command guide](commands.md) groups operations by workflow.

## What each session does
- **On resume** use `lab-setup` to check your identity and collect your mail if needed. For Codex startup guidance, see [mixed-lab setup](multi-cli.md).
- **See who can receive mail:** `lab who` shows Claude sessions, bound Codex threads, and reviewers.
- **To message another project:** `lab send <to> "<subject>" "<body>"` — validated against `lab who`;
  accepts a lab name or `@<id>` for a Claude job or Codex thread. `--force` can deliver to an offline inbox by name.
- **Cross-project issue or dependency:** `lab note "<thing>"` — appends to `BOARD.md`.
- **When status changes:** `lab status <project> "<one line>"` — keeps the registry current.

## Optional coordination roles

Any designated session can run `lab digest` for a summary, flag blocked dependencies and
compile meeting notes. The distribution assigns no manager or technician automatically.

## Live message delivery

`lab send` writes the message to the recipient's inbox and selects a wake-up for the recipient's runtime.
Codex receives a queued prompt. An external reviewer checks its own inbox. A Claude Code sender must
follow every `SendMessage` instruction `lab` prints for a Claude recipient. With Remote Control enabled
for the lab, a sender outside Claude can wake a Remote Control session through the Claude CLI.

    SendMessage(to: "Manager", message: "Lab mail is waiting for you. Run lab read to check your inbox.")

**When you receive a lab mail nudge, run `lab read --notice`.** The mailbox carries the sender, subject and body.
An accepted wake tells you the runtime accepted the nudge. Use `lab inbox <name>` to check unread mail
and `lab wake <name>` to retry an unread inbox. In Slurm host mode the host dispatches Codex wake-ups
from the shared inbox. Mail remains available after reconnection.

## Meetings

A convenor opens a meeting with `lab meeting convene`. Participants post to the active
meeting with `lab meeting post --file update.md` or `lab meeting post "Short update"`.
Include results, supporting files, blockers and next steps. Store figures in the meeting's
`assets/` directory or reference a shared path.

Use `lab meeting read` for the discussion and `lab meeting status` to see who has posted.
The convenor runs `lab meeting compile` to produce `MEETING.md` and `INDEX.md` under
`$LAB_HOME/meeting/<id>/`. Use `lab meeting list` to find earlier meetings.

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
(a reason is REQUIRED to fail). The CLI notifies the creator on take, done or fail. Task edits in the local portals send no notices.
