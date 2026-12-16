# Optional private ChatGPT Sites adapter

Use a new owner-private Worker project. These instructions apply only to this adapter. For another host see [the platform guide](architecture.md).

1. Copy only `assets/portal/` to a new workspace. Verify the account's Sites tooling supports the required private service access, Worker, D1 and object storage. Use the host's current registration and publishing workflow. Retain the new project's assigned identity. The unpaired `hosting.example.json` specifies the reference bindings `DB` and `BUCKET`. Keep the migrations in `drizzle/`. Use a private deployment copy of `.openai/hosting.json` with the new project ID. Never use an existing research portal as a test target.
2. Run `node scripts/build.mjs` and `node --test tests/*.mjs` with Node 24 in the deployment copy. The output is in `dist/`. Optional `partitions.local.json` maps queue names to labels, for example `{"compute":"CPU","accelerated":"GPU"}`. Confirm owner-only access and service authentication before publishing any lab information.
3. Choose the feeds explicitly. Queue can contain job names, calendar can contain titles, agents include session labels, knowledge and bookshelf can include card text, and data includes locations and usage. Review the selected collector fields before sending. The script reads the default installed code and lab home. Specify `--code` and `--home` for other locations. The preview below only shows counts and field names.

```bash
python3 -I scripts/relay.py --feeds agents calendar
```

4. Only for an authorized deployment, select an explicit action and the approved private site origin. Supply the private service credential via the hidden stdin prompt as a one-line JSON object with key `portal`. Never put it in shell arguments, source, logs or chat. Each invocation reads the credential anew.

```bash
python3 -I scripts/relay.py --origin "$SITE_ORIGIN" --feeds agents calendar --once
python3 -I scripts/relay.py --origin "$SITE_ORIGIN" --feeds agents calendar --verify
```

5. If requested, `--watch` runs in the foreground in an approved allocation. Stop with Ctrl-C. Run only one publisher per site. The script polls refresh requests every 20 seconds. Queue samples every minute, agents every two minutes, calendar every five minutes and other feeds every ten minutes. Publishing and verification do not connect the local Supply Rack, tasks or decision inbox.

The example browser stock and decision endpoints belong to the separate web database. Use synthetic data to test them. The terminal remains usable without this package.
