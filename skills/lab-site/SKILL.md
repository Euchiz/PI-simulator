---
name: lab-site
description: Build an optional private web dashboard for a PI-simulator lab from a portable frontend, snapshot contract and Worker example. Use when the owner asks for hosting or a custom website, including implementations outside ChatGPT Sites.
---

# Build a lab web dashboard

The core includes `lab portal --browser` for a local virtual desktop and `lab portal --serve` for manual local access. Both work without this skill. This skill is an optional development kit. Start with the template and synthetic fixtures. The owner chooses the hosting environment, audience and data to expose.

1. Read [the platform guide](references/architecture.md). Confirm the approved host and authentication mechanism. Work on a separate clean copy of `assets/portal/`. Keep live lab state, service credentials, Git metadata and deployment identifiers out of the source.
2. Build the local example with Node 24 from the template folder. Run `node scripts/build.mjs` and `node --test tests/*.mjs`. The HTML, CSS, JS and API fixtures are usable by any coding agent. A static file host alone cannot serve the API.
3. On ChatGPT Sites use [the hosting notes](references/hosting.md) and the available Sites tools for a fresh private deployment. Else implement the host adapters in the platform guide. Require a trusted authentication layer before every route. If the environment cannot enforce private access, keep the build offline.
4. Start empty. Implement only the requested views. Decide which fields can leave the HPC before connecting any source. `scripts/relay.py` previews field names and record counts by default. Publishing requires explicit feeds, an origin, a service credential and a send action. There is no automatic pairing.
5. Test with synthetic records, including older snapshots, duplicate refreshes, denied requests, same-origin writes, retry receipts and stale edits. Confirm the owner can sign in and an unauthenticated client cannot read or write. Only connect approved data after this succeeds.

The example web inventory and reminders use separate hosted stores. The supplied relay does not send or change terminal supplies, tasks or decisions. Preserve local ownership until a deliberate integration is implemented. Label separate demo records clearly or hide those views. Report which parts were built, hosted, authenticated, paired and tested.
