# Platform guide

Build the same interface on a private host using a separate project directory. The frontend is ordinary HTML, CSS and browser JavaScript. It uses same-origin URLs. Any platform can reuse it with an authenticated HTTP backend. Start with synthetic records from `assets/portal/tests`. No ChatGPT account is required to run the template tests.

## Components

| Source in assets/portal | Reuse | Replace for another host |
| --- | --- | --- |
| `src/index.html`, `portal.css`, `portal.js` | Navigation, overview, jobs and calendar | Branding and the authenticated wrapper |
| `src/visuals.js`, `apps.js`, `aim-map.js` | Partition charts, dataset table, bookshelf, roster and aim tree | Build-time partition labels if needed |
| `src/inventory.js` | Stock and order forms, explicit saves and version checks | Storage integration and any optional controls |
| `src/worker.js` | Request and response contracts, field allowlists, revision handling | Worker entry point and authentication |
| `src/*-worker.js`, `drizzle/*.sql` | Hosted order transitions, stock events, decision deduplication and SQL | D1 database connection, bind and transaction adapters |
| `scripts/build.mjs` | Asset assembly and server bundle | Hosting manifest and upload process |

Retain the visual language of dark green controls, neutral surfaces, amber warnings and textual statuses. The dashboard should show observation times. Distinguish empty, unavailable and stale data. Keep independent **Refresh** actions, explicit **Save** on mutations and keyboard-accessible forms. Keep lists compact on large screens and expose item details at a comfortable touch size on phones.

## Adapting the Worker

The build emits an ES module whose default export has a `fetch(request, env)` method. An alternative server can call this function with Web-standard Request and Response objects, or implement the routes below directly. Preserve the asset routes and only expose dashboard routes behind authentication. Never serve source directories or a raw lab home.

- **Authentication** is delegated to the private gateway. The example assumes a trusted, authenticated browser user or authenticated publishing service. An arbitrary client can forge headers on an ordinary web server. Authenticate at your gateway, reject unknown identities, strip untrusted forwarding and identity headers, and set a verified browser identity internally. Authorize service paths separately. Preserve same-origin checks and deny browser uploads to sync endpoints. Require HTTPS when deployed.
- **Snapshots** use `env.BUCKET` with get, head and conditional put. The fake bucket in `tests/pilot.mjs` documents the interface. A database table with key, JSON body, version and metadata works. Compare the expected version on each write, reject stale observations, and use an atomic insert for a new key.
- **Hosted examples** use `env.DB` with prepare, bind, first, all, run and batch. See the SQLite test doubles in `tests/supply.mjs` and `tests/decisions.mjs`. Keep single-transaction batch semantics. The reference stock events use integer thousandths and unique retry IDs. These are independent hosted examples. Mark them as such if displayed.

## Read-only snapshot contract

The six feed names are `queue`, `calendar`, `agents`, `knowledge`, `data` and `bookshelf`. The field lists and size checks are in `src/worker.js`. All row values are strings. A synthetic upload body looks like this.

```json
{"version":1,"at":"2026-01-01T12:00:00.000Z","ack":"","rows":[{"id":"42","name":"example","partition":"compute","agent":"reader","state":"RUNNING","elapsed":"0:12","limit":"1:00","reason":""}]}
```

| Method and path | Purpose |
| --- | --- |
| GET /api/views/overview or /api/views/{feed} | Return snapshots, observation times and outstanding requests |
| POST /api/refresh?feed={feed} | Queue a refresh for a fixed feed, coalescing repeated clicks |
| GET /api/sync/requests | Read pending IDs as the trusted publisher |
| PUT /api/sync/{feed} | Upload a newer snapshot and acknowledge the corresponding request ID |
| GET or POST /api/supply | Read or save independent hosted inventory |
| GET /api/decisions and POST /api/decisions/{id} | View or clear a hosted reminder |

The relay runs on the HPC. The server can request a fresh snapshot only by feed ID. Keep the publisher limited to fixed collectors. Reject arbitrary paths, shell commands and queries. For another host, reuse `observe` in `scripts/relay.py` and implement the private transport in your own adapter. The included origin validator and service header are specific to ChatGPT Sites.

## Local ownership

The terminal stores stock and orders together in `supply.db` and reminders in `decision-requests.db`. The example never replaces these databases. For a future shared inventory, design a single authoritative writer and an authenticated operation queue. Apply operations on the HPC using `lab_store.change` with an operation ID and expected item revision. Return an explicit receipt and refresh from the committed state. Never overwrite local stock from a hosted snapshot or synchronize the two SQLite files directly. Decide separately how reminder creation and clearing should propagate.
