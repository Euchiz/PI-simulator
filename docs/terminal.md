# Terminal portal

Run `lab portal` from a UTF-8 interactive shell, including SSH and tmux. The dashboard runs in the foreground and exits with **Q**. It uses Python curses, SQLite and existing lab readers. It starts no server, browser, model, web publisher or background job. No separate configuration is needed.

Use **Tab** or **← →** to switch views, **↑ ↓** to select a row and **Enter** for details. **/** searches the current view, **Esc** clears a search or closes a dialog, **R** refreshes and **?** shows keys. Use **Ctrl-U** to clear a field. **Enter** accepts each field, **S** commits the reviewed form and **Esc** discards it. Letter shortcuts use lowercase.

| Key | View | Actions |
| --- | --- | --- |
| 1 | Overview | Counts, queue summary, open dates and pending decisions. Select one reminder and press D to clear it. |
| 2 | Jobs | Counts by partition with a solid running bar and a shaded waiting bar, followed by jobs for your own Slurm account. Details include pending reason and time limit. |
| 3 | Calendar | Current month with scheduled days marked. Use [ and ] for other months or A to toggle all open dates. |
| 4 | Agents | Registered identities, runtime, status and last observation when available. |
| 5 | Knowledge | The tree opens with aim titles only. Space folds or expands a branch. C toggles claims. Search includes hidden claims and folded branches. Enter shows IDs, status, review notes and evidence. |
| 6 | Data store | Search registered metadata. The dashboard does not open the dataset itself. |
| 7 | Supply rack | O cycles through stock, order sheet and history. See the controls below. |
| 8 | Bookshelf | Papers grouped by kind. Enter opens metadata and the local card. |
| 9 | Tasks | N adds an untagged task. T takes, X releases and F completes it. A toggles history. Terminal changes send no notices. |
| 0 | Decisions | Agent, request time and question. D clears only the selected reminder after confirmation. |

Use `lab portal status` to check local storage. In a noninteractive shell request a report explicitly with `lab portal --plain`, `lab portal jobs --plain` or `lab portal supply --orders --plain`. The output can contain record details. Choose where you send it. The portal reads local records and, under the Slurm profile, runs `squeue --local --me` for Jobs and Overview. Use R to request a new observation. A failed source is marked unavailable. Card readers limit file types, sizes and locations. Set `LAB_PORTAL_CARD_ROOTS` to approved experiment-card directories and `LAB_LIT_DIR` to the literature store.

Data store and Supply rack resize their columns with the terminal. An ellipsis marks a shortened field. Search uses the full value, and **Enter** opens the full record. The selected row uses your terminal’s reverse colors. Plain reports retain full table values and include claims in Knowledge.

## Stock and purchases

Inventory and purchases share `$LAB_HOME/supply.db`. **N** creates an item with its opening lot. **A** adds a lot, **U** uses stock, **+** restocks, **E** edits details and **X** archives a zero-balance lot. Locations are required. Expiry dates use YYYY-MM-DD. Quantities use the stock unit and up to three decimal places. A threshold compares the total across all active lots.

**P** plans a new item. **B** on an existing stock row plans a reorder. In the order sheet, **E** edits, **B** records an actual purchase, **V** receives the full order into a new lot and **X** cancels an open order. The received order moves to History while its lot appears in Stock. No purchase is placed with a vendor. Refresh before retrying a stale form.

The same operations work through the CLI. Replace the example IDs with IDs printed by the previous command.

```bash
lab supply add --name Labels --unit sheets --qty 40 --location Cabinet --threshold 10
lab supply find Labels
lab supply show ITEM
lab supply use ITEM --qty 2 --lot-id LOT
lab supply restock ITEM --qty 5 --lot-id LOT
lab supply list --low
lab supply plan --item ITEM --qty 20
lab supply plan --name Notebooks --unit packs --qty 2 --vendor Example
lab supply orders
lab supply edit-order ORDER --qty 3 --note "Revised quantity"
lab supply ordered ORDER
lab supply receive ORDER --location Shelf --lot A
lab supply orders --status received
```

Use `--json` for automation. Mutations commit synchronously. Each returns an operation ID and revision. Use a unique `--operation ID` for a retryable command. Repeating the same request with that ID returns its receipt. A different request with the same ID fails. Use `lab supply receipt ID` to check a result. Supply `--expected REVISION` to reject edits based on an old item revision. Stock totals and order state changes commit together. Keep the database and its history in the lab backup.

## Reminders and optional hosting

A registered agent uses `lab decision "one short question"` only for a blocking decision or requested reminder. Identical outstanding questions from the same agent are deduplicated until cleared. Use `lab decision --list` or `lab decision --clear ID` for the same local inbox. Cleared rows remain in the private database.

For a visual view of the same local data on a virtual desktop, see the [browser portal](browser.md).

The separate **lab-site** skill contains web development material. Installing the terminal does not pair any site or publish records. Existing hosted mirrors and outboxes require a deliberate migration. Keep those lab homes separate. Terminal output, shell history, other lab commands and external agents have their own behavior. The portal does not manage account or agent policies.
