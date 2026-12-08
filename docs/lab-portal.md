# Private lab portal for PI-simulator

**Status** — Proposed implementation plan, 2026-12-08. Start with a private pilot alongside the working Slurm monitor. This document is the handoff for implementation.

## Product and ownership

The portal is one signed-in workspace for the lab. At a desk, the PI can see what is running, what is due, and which evidence supports an aim. At the bench, the PI can find a supply, record stock used or received, and see confirmation that it was saved. Agents on the HPC can query the same inventory from the lab CLI.

| Surface | Authoritative source | First-release behavior |
| --- | --- | --- |
| Overview | Summaries from the app snapshots and Supply Rack | Show running and pending jobs, recently observed agents, upcoming deadlines, aims awaiting review, and low stock. Each metric opens its filtered list. Display the time window or inclusion rule alongside ambiguous counts. A missing feed displays “Unavailable”. |
| Queue | Slurm via the existing collector and attribution rules | Preserve job ID, name, submitting agent, scheduler state, array rows, and freshness. Show “Unrecorded” for an unknown agent. Keep the working monitor available during the pilot. |
| Calendar | Lab calendar in `$LAB_HOME/calendar.db` | Agenda and month views with deadlines, milestones, owner, status, and source time zone. Preserve date-only entries as dates. Existing reminder delivery continues through PI-simulator. |
| Agents | PI-simulator's registered roster and existing runtime observations | List agent identity, role, observed state, last-seen time when known, and linked jobs where attribution exists. Distinguish an unknown observation from an offline agent. |
| Knowledge map | `knowledge.db` plus the referenced experiment cards | Follow stable aim ID → child aims or claims → evidence card. Display aim verdict, claim status and setting, and evidence provenance. Use the existing aims tree and knowledge map HTML as interaction references. Preserve retracted and superseded statuses in historical views. |
| Data store | Dataset registry in `datasets.db` | Search metadata by ID, study, accession, subset, or tags. Show verification, responsible agent, usage, and storage reference. Keep dataset contents on the cluster. |
| Supply rack | Site D1 database, mirrored to `$LAB_HOME/supply.db` | The only app with record-editing controls. Add items/lots, change location or metadata, and record stock used or received from a phone. Show quantities, low-stock status, expiry, and last edit. |
| Bookshelf | `literature.db` plus selected literature card fields | Search title, author, year, DOI, and aliases. Show paper cards, availability, and wanted records. Link to the DOI when available. |

**Visual design.** Reuse the Seine Lab OS palette and shared shell conventions from its [design system](https://github.com/virblue/seine-labOS/blob/main/docs/design-system.md). Use mist-white surfaces, graphite text, viridian actions, blue focus indicators, and amber for attention. Use a common app navigation with deep links, a wide map on desktop, and large stock actions and a reachable Save button on mobile. Pair status colors with text. Reuse suitable design tokens independently of the legacy Supabase application.

## Manual Save and Refresh

These controls are part of the first release. Scheduled updates complement them.

- **Save** appears on every Supply Rack edit form, including quick Use and Restock actions. Changes stay in a local draft until the user selects Save. Show the item, lot, unit, and proposed change before submission. Disable repeat submission while pending. Confirm success only after the hosted transaction commits and show the resulting quantity or revision. A successful save is immediately visible on the site, including while the lab allocation is offline.
- **Failed or uncertain Save** retains the draft. A retry uses the same operation ID. A stale metadata revision shows the current value alongside the draft so the user can reconcile and save. Leaving or refreshing a dirty form must preserve the draft or ask before discarding it. Only confirmed writes update overview totals.
- **Refresh** appears on the overview and every app. It immediately reloads the latest hosted data, keeps the current filters, and shows the source observation time. Supply Rack reads committed inventory directly. On an HPC-backed app it also queues a request for a fresh source snapshot. Overview Refresh requests the feeds used by its metrics. Multiple clicks can share one outstanding request per feed.
- The HPC sync process checks for these requests over outbound HTTPS, independently of the normal export cadence. Show “Refresh requested” until a new observation acknowledges the request. If the node is offline, retain the previous snapshot and show its age and pending state. Reloading the browser or receiving an HTTP success for the request must not reset the source timestamp. A changed snapshot and a successful fresh observation of unchanged data both complete a refresh.
- Keep writes, page reads, and scheduled sync independent. Opening a page or typing in a form should not produce an HPC write. A user can refresh the view, save a supply change, or query the local mirror without adjusting any schedule.

## Components and data flow

**PI-simulator owns the cluster side.** Keep the feed exporters, sync entry point, host lifecycle hook, inventory mirror, and query CLI here. Prefer existing domain readers and machine-readable exports. Where none exist, add a small read-only exporter beside the domain implementation. Read SQLite through consistent read transactions. The generated HTML and Markdown are references for the views, not the transport format.

**A companion Sites project owns the browser side.** Keep UI routes, the Worker, storage migrations, and the site deployment manifest together. Use hosted snapshot storage for read-only feeds and D1 for durable inventory and refresh requests. Begin with the current monitor's collector/Worker contract as the Queue integration point. Before sharing its feed, check the deployed routes, credentials, and audience. Use one Slurm collection per interval, with a compatible publisher or feed reader for the pilot. Keep the old monitor working through cutover.

**One active sync process per lab.** Attach it to the managed lab allocation lifecycle and use the existing ownership/locking conventions so a rotation or tmux detach does not leave competing publishers. On startup, reconcile pending refreshes and resume the inventory cursor. Expose a heartbeat, last success per feed, and last inventory revision applied. Use bounded retries with backoff and advance each feed independently. Lab hostnames, credentials, and runtime data belong in deployment configuration, outside the repositories.

**A small contract per feed.** Publish a versioned payload with feed name, schema version, source observation time, record IDs, and records. Store receipt time separately. Validate before replacing the last successful snapshot. Reject older observations arriving after newer ones. Distinguish a successful empty result from a source error. Preserve the last success on errors. Start with the queue's current one-minute cadence and 150-second stale threshold. Choose configurable cadences and stale thresholds per other feed during the pilot. Skip unchanged bulk uploads, while still recording successful observations. An app added later supplies its exporter, schema, route, and fixtures. Reuse the same refresh and status behavior.

**Access.** Preserve the pilot's owner-private audience. Require authenticated reads, authorize inventory writes on the server, and scope service routes to the sync process. The browser cannot submit a shell command, an arbitrary file path, or an SQL query to the cluster. Export only the fields selected for each view. Resolve card references on the HPC to approved display fields. Keep session transcripts, credentials, raw datasets, and paper PDFs outside the snapshots.

## Supply Rack and the local mirror

Use stable item and lot IDs. An item has a name, category, stock unit, optional reorder threshold, and archive state. A lot has an item ID, optional lot label and expiry, storage location, and on-hand quantity. If a label is unavailable, allow an unlabeled lot with its own stable ID. Use one explicit unit per item and a defined decimal precision. Keep quantities in that unit and reject a stock change that would make a lot negative. An archived lot remains visible in inventory history.

For each Save, the Worker validates the change and atomically commits the record update and its ordered change entry. The entry carries a unique client operation ID, server revision, actor, server timestamp, affected IDs, and sufficient resulting state to replay the change, including archives. Use deltas for consumption and restocking. Check expected revisions for metadata edits. Duplicate submissions return the original result. Concurrent saves must neither lose a stock movement nor deduct stock twice.

The HPC downloads an initial consistent snapshot with its high-water revision, then fetches ordered change pages after that revision. Apply each page and advance its cursor in the same SQLite transaction. If the cursor expires or the schema is incompatible, rebuild from a complete snapshot into a temporary database, validate it, and replace the mirror atomically. Keep the previous usable mirror on failure. Follow the lab's SQLite conventions for its shared filesystem. Store source revision and last successful check time separately so users can tell an unchanged inventory from a stalled sync.

### Proposed CLI

Ship `lab supply` as soon as the local `supply.db` contract is ready. Wire it into the usual `bin/lab` dispatch, help, and installation paths alongside `lab data` and `lab lit`. The initial commands are queries and require neither Sites credentials nor a network connection.

```sh
lab supply list
lab supply list --low
lab supply list --location "Cold room"
lab supply find "pipette tips"
lab supply show <item-id>
lab supply status
```

List and find show stable item IDs, totals and units. Show includes per-lot balances, locations, expiries, and the source revision. Status reports mirror readiness, revision, and last successful sync. Support machine-readable JSON for agent queries. A stale mirror remains queryable with a freshness indication. A missing mirror produces a clear “inventory has not synced yet” result and a nonzero exit. An initialized empty mirror is a successful query with zero rows.

## Delivery order and acceptance

| Stage | Deliverable | How to verify it |
| --- | --- | --- |
| 1. Private pilot | Companion site shell, Queue and Calendar, overview, outbound sync, manual Refresh | Compare queue rows and a real calendar deadline against the lab CLI. A manual refresh is acknowledged even when content is unchanged. Stop the exporter and confirm the last good view stays visible with its actual age. |
| 2. Bench-to-HPC round trip | Supply Rack, explicit Save and Refresh, durable inventory changes, local mirror and `lab supply` | Add a pilot item from a phone, use stock while the HPC is disconnected, reconnect, and verify the quantity and lot through `lab supply show`. Replay a timed-out Save and interrupt the mirror mid-page. Verify one deduction, one change entry, and the correct cursor. |
| 3. Remaining apps | Agents, Knowledge Map, Data Store, Bookshelf, and remaining overview metrics | Match representative records and counts to the authoritative sources. Follow an aim to a real claim and card. Verify a repeated accession with two subsets, a wanted paper, and an agent with unknown status. All of these views expose Refresh and are read-only. |
| 4. Operational handoff | Startup after allocation rotation, recovery instructions, backup and restore drill | Rotate the node and verify one active publisher, freshness timestamps, pending refresh completion, and mirror catch-up. Restore inventory from a backup into an isolated store and reconcile lot balances and revision. Verify the independent queue monitor before considering cutover. |

During the pilot also exercise two simultaneous stock edits, a stale metadata edit, a failed feed alongside a healthy one, an overdue deadline across time zones, and a small phone viewport with an unsaved draft. Use synthetic inventory in automated tests. Keep fixture credentials and private lab records out of Git.

**Implementation starting points.** In this repository see [calendar](calendar.md), [knowledge map](knowledge-map.md), [dataset registry](dataset-registry.md), [literature](literature.md), and [compute-node operation](compute-node-mode.md). Inspect the existing Slurm monitor's `collector.py`, `attribution.py`, Worker, and README before defining the queue adapter. Confirm the host hook and minimum export fields against the deployed lab version when implementing stage 1.
