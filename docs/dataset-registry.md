# Dataset registry

`lab data` indexes dataset locations, provenance, usage and verification records in
`$LAB_HOME/datasets.db`. The data files stay in their original locations.

## Check before acquiring data

```bash
lab data check STUDY-001
lab data find "pilot"
lab data list
lab data show pilot-a
```

`check` returns exit status 1 for an exact ID or accession match or a possible text match.
It returns 0 when it finds no matches. Review the reported locations, samples and verification
before deciding whether to acquire another copy. Search results reflect the registry only.

## Register a dataset

Use a unique ID for each dataset. A repeated ID blocks the write. A repeated accession
produces a warning and is allowed because a single study can have several subsets.
Use `--subset` to distinguish them.

In this example, replace the sample metadata and path with those of an existing dataset.

```bash
lab data add --id pilot-a --study-name "Pilot study" \
  --accession STUDY-001 --subset "A" --location "$PWD/data/pilot-a" \
  --status-line "Awaiting verification" --usage "Input for the pilot report" \
  --samples "12 records" --tags "pilot,report"
```

The CLI records who created or updated the entry. Use `--provenance` for the source or
processing recipe. Mark a dataset verified only after checking its contents. For example,
if you compared all 12 files with the source manifest and confirmed their checksums, record

```bash
lab data update pilot-a --status-line "12 files checked" \
  --verified --verified-how "Matched 12 filenames and checksums against the source manifest"
```

After moving files, use `lab data mv ID NEW_PATH` to update the recorded location.
This command updates the registry only. With `--symlink`, it also attempts to create
a link at the old location if that path is empty.

## Maintenance and backup

Use `lab data find`, `list` and `show` for current records. Writes use a file lock and
a SQLite transaction. Snapshot generation runs separately.

| Command | Result |
| --- | --- |
| `lab data render` | Writes a readable `DATASETS.md` snapshot in the lab directory. |
| `lab data export` | Exports registry metadata to `datasets.csv` in the same directory. |
| `lab data audit` | Checks registered paths and reports missing locations and unverified rows. |
| `lab data maint` | Runs all three operations. |

The [managed Slurm host](compute-node-mode.md) schedules daily maintenance.
Other installations can run these commands on demand. Keep exports private and
[back up](AGENT-SETUP.md#configuration-and-backups) both the registry and the underlying files.

## SQLite schema

```sql
CREATE TABLE datasets (
  id            TEXT PRIMARY KEY,     -- short slug, e.g. study-a-2024   (dup -> BLOCK)
  study_name    TEXT NOT NULL,        -- human study/paper name
  accession     TEXT,                 -- SRA/ENA/GEO/PRJNA...  (NOT unique; a super-family spans many)
  subset        TEXT,                 -- which slice of a super-family this row covers (free text)
  paper_url     TEXT,
  location      TEXT NOT NULL,        -- absolute storage path
  tags          TEXT,                 -- free-text keywords; queryable across rows
                                      --   e.g. "nanopore in-vivo timecourse"
  samples       TEXT,                 -- free-text: what samples are in it, at a glance
                                      --   e.g. "treated x2 + matched control x2 + unmod spike-in"
  status_line   TEXT NOT NULL,        -- the agent's own plain-language current status. Read it,
                                      --   understand it. e.g. "26/26 signal_bams done; verified."
  verified      INTEGER DEFAULT 0,    -- 0/1 — passed a real verification gate (not just exit 0)
  verified_how  TEXT,                 -- what was checked, e.g. "SA/SAindex non-zero; 80% mapped"
  usage         TEXT NOT NULL,        -- what it is + how to use it (required; scope = everything-if-clear)
  size_bytes    INTEGER,              -- cleanup prioritisation (optional)
  n_files       INTEGER,
  md5_checked   INTEGER DEFAULT 0,
  pair_of       TEXT,                 -- id of matched dataset (treated<->control), optional
  role          TEXT,                 -- treated|control|training|validation|benchmark|... optional
  ref_genome    TEXT,                 -- genome/annotation + coord system, optional
  benchmark_valid INTEGER,            -- 1/0/NULL usable as a generalisation benchmark? optional
  benchmark_note  TEXT,               -- e.g. "group-I intron, in RNA-FM pretraining — control only"
  provenance    TEXT,                 -- pipeline commit / command / recipe path, optional
  notes         TEXT,
  added_by      TEXT,                 -- session/agent that created the row (INTERNAL)
  updated_by    TEXT NOT NULL,        -- who last touched it = who to reach out to (INTERNAL)
  created       TEXT NOT NULL,
  updated       TEXT NOT NULL
);
CREATE INDEX ix_accession ON datasets(accession);   -- NOT unique: one super-family spans many rows

CREATE VIRTUAL TABLE datasets_fts USING fts5(
  id, study_name, accession, subset, tags, samples, status_line, usage, notes,
  content='datasets', content_rowid='rowid'
);  -- + insert/update/delete triggers to keep it in sync
```
