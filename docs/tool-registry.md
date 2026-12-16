# Tool registry

Use `lab tool` to record how to run software that already works in your environment.
The registry stores instructions in `$LAB_HOME/tools.db`. It does not install packages
or run the commands in the records.

## Find a tool

```bash
lab tool find "json"
lab tool list
lab tool show json-format
```

Search by name, purpose or tag. Use the ID from a matching row with `show` for the full
command, environment, known limitations and verification history. A search with no matches
returns exit status 1. An unregistered tool may still be installed.

## Register and verify

This example records Python's built-in JSON formatter. Run it in a test lab to try the workflow.

```bash
lab tool add --id json-format --name "JSON formatter" \
  --desc "Validate and format JSON" \
  --path "$(command -v python3)" \
  --invocation 'python3 -m json.tool input.json' \
  --env "Python 3 on PATH" --tags "json,formatting"

printf '%s\n' '{"sample": 42}' | python3 -m json.tool
```

After confirming that the formatter prints the sample object, record the check.

```bash
lab tool update json-format --verified --verified-how "Formatted a sample object from standard input"
lab tool show json-format
```

The registry records the verifier and date. Verification becomes stale after 90 days by
default. Set `LAB_TOOL_VERIFY_STALE_DAYS` in `lab.env` to change the interval.
Keep credentials out of commands and examples.

Use `lab tool update` for corrections to the same installation. For another version or checkout,
choose a distinct ID and link the records with `--related`. Use `lab tool deprecate OLD_ID --for NEW_ID`
to preserve references when replacing a tool.

## Maintenance

`lab tool audit` checks registered paths and reports missing, stale or unverified entries.
`lab tool maint` also writes `TOOLS.md` and `tools.csv` under `$LAB_HOME`. Run it on demand
or through the [managed Slurm host](compute-node-mode.md). For all commands, run `lab help tools`.
