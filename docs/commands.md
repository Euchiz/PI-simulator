# Lab command guide

Ask your agent for work in plain language. The agent can use `lab help` to find a command,
`lab help supply` for examples and `lab help supply plan` or `lab supply plan --help` for exact flags.
A help request skips lab configuration and command execution. Replace uppercase placeholders with your own values.
Check the output as well as the exit status. Several searches return a nonzero status for an expected result.
Use `-h` or `--help` as a separate argument before any `--` option terminator. A flag embedded in a longer message stays part of the message.

## Orient

### setup · startup

- `lab setup` collects your mail, marks it read and loads your tasks and aims.
- `lab setup NAME` also registers the session. Check the name with `lab who` first.
- `lab startup` prints the project briefing and leaves mail unread.

Ask the agent to use the lab-setup skill when joining or resuming. For an identity check without collecting mail, use `lab name` and `lab who`.

### name · whoami · who · roster

- `lab name` prints this session’s mailbox. An unregistered session can return status 1.
- `lab whoami` looks up the project for the current directory.
- `lab who` lists participants and their status. `lab roster tsv` gives a machine-readable list.
- `lab roster resolve NAME` checks a delivery target. Use `lab help register` for enrollment.

`lab roster bind NAME --thread UUID` changes the Codex routing table. `lab roster unbind NAME` removes the binding and keeps the mailbox. Resolve ownership before replacing any binding.

### inbox · read

- `lab inbox NAME` counts unread messages without collecting them. `lab inbox` lists mailboxes with unread mail.
- `lab read` collects this session’s mail and marks it read.
- `lab read --notice` handles a mail notification. Continue quietly if another check already collected it.

### task

- `lab task` shows outstanding work. `lab task list --mine` shows your tasks. `lab task list --open` shows unclaimed work.
- `lab task show ID` gives details. `lab task add --title TITLE --desc TEXT` creates a task.
- `lab task take ID` claims it. `lab task drop ID` releases it. `lab task tag ID NAME` suggests a participant.
- `lab task done ID --note TEXT` records completion. `lab task fail ID --note REASON` records failure.
- `lab task cancel ID` cancels the task. CLI changes can notify participants.

### cal

- `lab cal list --within 7` shows open dates through the next seven days, including overdue entries. Report overdue dates separately.
- `lab cal list --all` includes closed entries. `lab cal show ID` gives the owner and schedule.
- `lab cal add --title TITLE --on YYYY-MM-DD --owner NAME` creates a deadline.
- `lab cal done ID` completes it. `lab cal drop ID` cancels it.
- `lab cal tick --dry-run` previews notices. A live tick sends reminders and records delivery attempts.

## Investigate

### lit

- `lab lit find "topic"` searches the registry. `lab lit show ID` gives the record and available notes.
- `lab lit grep ID "pattern"` checks a passage. Use `lab lit text ID --pages 3-5` for context. Page numbers refer to the PDF.
- `lab lit list --wanted` shows missing papers. `lab lit add DOI` registers a paper and may download it.
- `lab lit attach ID FILE` adds an existing PDF. `lab lit card ID` locates the reading notes.

Check the source before citing it. Run `lab lit --help` for all actions.

### claim · facts

- `lab claim find "topic"` searches conclusions. Check status, setting and successors with `lab claim show ID`.
- `lab facts` lists established facts. `lab claim review` lists open claims for review.
- `lab claim add --statement TEXT --kind insight --setting CONTEXT --source SOURCE` records a finding.
- `lab claim confirm ID --status STATUS` records a judgment. `lab claim retract ID --reason TEXT` records a withdrawal.
- `lab claim link-card ID PATH` attaches a validated experiment card.

For a result marked holds, supply a validated card or an explicit, recorded --no-card reason. Use `lab help aim` to log directly under an aim.

### aim

- `lab aim tree --compact` shows the plan. `lab aim show ID` shows the verdict, history and evidence.
- `lab aim log ID --result TEXT --setting CONTEXT` records evidence without changing the verdict.
- `lab aim link CLAIM_ID AIM_ID` associates an existing claim with an aim.
- `lab aim propose --help` explains how to queue changes. `lab aim pending` lists proposals.

Keep aim IDs stable. Use a new, unused ID for a new node. Structural and verdict changes require PI approval. See `lab aim --help` for the available actions.

## Prepare

### tool

- `lab tool find "purpose"` searches before building or installing software. Status 1 can mean no matches.
- `lab tool show ID` gives the invocation, environment and limitations. `lab tool list` lists records.
- `lab tool add --id ID --name NAME --desc TEXT --invocation COMMAND` records a working tool.
- `lab tool update ID --verified --verified-how TEXT` records a check you actually performed.
- `lab tool deprecate ID --for NEW_ID` preserves old references. `lab tool audit` checks records.

Use `lab tool add --help` for optional fields. Record the conditions that cause a failure alongside its workaround.

### data

- `lab data check ACCESSION` checks for duplicates before a download. Status 1 with reported matches means review them. Status 0 means no registry match. Investigate errors before proceeding.
- `lab data find "topic"` searches metadata. `lab data show ID` gives the location, provenance and verification record.
- `lab data add --id ID --study-name NAME --location PATH --status-line TEXT --usage TEXT` registers a dataset.
- `lab data update ID --status-line TEXT` records a change. `lab data mv ID NEW_PATH` updates the location.
- `lab data audit` returns status 2 for missing paths. `lab data maint` also refreshes the Markdown and CSV summaries.

The registry stores metadata. Separate subsets may share an accession. Give each a distinct ID and specify --subset.

### supply

- `lab supply find "item"` and `lab supply show ID` locate stock and lots. `lab supply list --low` checks thresholds.
- `lab supply orders` lists open purchases. `lab supply orders --status all` includes history.
- `lab supply plan --item ID --qty N` plans a reorder. For a new item use `lab supply plan --name NAME --unit UNIT --qty N`.
- After purchase confirmation, run `lab supply ordered ORDER_ID`. After full delivery use `lab supply receive ORDER_ID --location PLACE` to add the lot to stock.
- `lab supply add --name NAME --unit UNIT --qty N --location PLACE` records stock. Use `lab supply use ID --lot-id LOT --qty N` for consumption.

Changes save locally. No command places an order with a vendor. For retries, supply a unique --operation ID on the first write and check `lab supply receipt ID` before retrying. See `lab supply --help` for edits, restocking and cancellations.

## Execute

### portal

- `lab portal` opens the terminal dashboard. Press R to refresh and Q to quit.
- `lab portal --browser` asks for confirmation on a local desktop and opens a signed-in tab.
- `lab portal --serve` prints a private one-time code in an interactive terminal.
- Both return the shell prompt. Add `--foreground` to either command to keep a new server attached to the terminal.
- `lab portal status` checks availability. `lab portal stop` closes this node’s local server for all tabs.
- `lab portal jobs --plain` reports queue status. `lab portal supply --orders --plain` reports open purchases.

Agents can use --plain for a noninteractive report. Reports can contain private records.

### node

- `lab node status` reports local mode on the current machine.
- `lab portal jobs --plain` checks your Slurm queue when squeue is available in the Slurm profile.
- Managed hosting is experimental and disabled in this distribution. Commands including `lab node enter` and `lab node start` cannot allocate or attach to a job.

For a separate research job, verify `lab name` first and pass `--comment="lab-agent:$(lab name)"` to sbatch, including arrays and wrappers.

## Record

### card

- `lab card new DIR --claim ID` creates a CARD.md template. Use --aim ID to reference an aim.
- `lab card check PATH` validates a card. Resolve relative paths from the card directory.
- `lab claim link-card ID PATH` attaches the card. `lab card show ID` displays the linked card.

Fill in setup, implementation, outcome and limitations. Include the script and an actual output artifact.

### map · know · branch

- `lab map` refreshes KNOWLEDGE_MAP.html in the lab directory.
- `lab know app --out FILE` writes the interactive map. `lab know export --out FILE` writes a JSON snapshot including card text. Keep these files private.
- `lab branch` is deprecated. Use `lab aim tree` for structure and --topic for free-text claim tags.

### board · note · status · digest

- `lab board` displays announcements. `lab note "text"` appends an announcement.
- `lab status NAME "update"` changes a project's status. `lab projects` lists registered projects.
- `lab digest` writes a summary to digest.md.

## Communicate

### send · broadcast · wake · watch

- `lab who` lists recipients. `lab send NAME "Subject" 'Body'` delivers a message to one mailbox.
- `lab broadcast "Subject" 'Body'` sends to registered projects. Use single quotes for literal text or supply the body on standard input.
- After sending, follow any runtime delivery instructions. `lab wake NAME` retries a wake-up for unread mail. Check `lab inbox NAME` before retrying.
- `lab watch` is retired. On a mail notification, use `lab read --notice`.

### meeting

- `lab meeting list` lists meetings. `lab meeting read` shows the current agenda and posts. `lab meeting status` lists participation.
- `lab meeting convene LABEL` opens a meeting. `lab meeting post --file PATH` adds an update.
- `lab meeting compile` writes the record. `lab meeting close` closes the meeting. `lab meeting checkin` sends a nudge.

### decision

- `lab decision "One-line question"` creates a reminder for a blocking PI decision or an explicitly requested reminder. Ask in chat as well.
- `lab decision --list` shows pending reminders. The owner can dismiss one in either local portal or with `lab decision --clear ID`.

Routine questions and progress updates stay in chat.

### ext

- `lab ext` lists external reviewers. `lab ext NAME status` checks one reviewer. `lab ext NAME threads` lists conversations.
- `lab ext setup NAME` creates adapter files. `lab ext NAME start` launches the bridge. Use stop or restart to manage it.
- `lab ext NAME send "Subject" 'Body'` sends material for external review. The subject identifies the thread.
- `lab ext NAME logs` shows logs. `lab ext keepalive NAME` starts a stopped bridge.

Review what the external service can receive before sending material.

## Admin

### install · configure · init

- From the release directory run `./install.sh --auto` for a new installation. Add --check to preview.
- `lab install --auto` repairs missing skill links for an installed lab. `lab install --help` lists options.
- `lab configure --hooks codex --project PATH` adds a startup briefing to a project. Use --hooks claude for Claude Code.
- `lab init PATH` initializes local registries. Use the installer for first-time setup.

### upgrade

- Check `lab --version`. Verify the newer release and extract it in a fresh directory.
- Use `lab upgrade PATH --check` to preview, then `lab upgrade PATH` with the extracted PI-simulator directory.
- From the newer release, `./install.sh --upgrade` also works for v0.8.0. Existing lab settings and data stay in place.

### uninstall

- `lab uninstall` previews removal. Use `lab uninstall --yes` to remove the managed code, launcher and matching standard skill links.
- Your lab records, configuration and project files stay in place. Remove optional project briefings first with `lab configure --hooks codex --project PATH --remove` or use --hooks claude.

### register · projects · manager · technician

- Ask each intended session to use the lab-setup skill in its research project.
- `lab register --codex NAME "$PWD"` binds the current Codex thread. `lab register NAME "$PWD"` enrolls a named Claude Code job under its current name.
- Use a unique mailbox. Confirm the result with `lab name` and `lab who`. `lab projects` lists project entries.
- `lab manager` and `lab technician` display optional local role templates.

### doctor · health

- `lab doctor --json` checks local installation health without sending reminders.
- `lab health` writes HEALTH.md, runs a live calendar check and may send notices or configured alerts.

Use doctor to check readiness. A successful check does not verify live message delivery.

### refresh · migrate

- `lab refresh --all --dry-run` previews which Claude sessions would stop. `lab refresh NAME` or `lab refresh --all` stops sessions for a manual resume.
- `lab migrate` is experimental and disabled in this distribution. Local sessions stay on the current machine.
