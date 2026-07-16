# Data Analyst Agent

Self-contained home for the Redash query-building agent. The agent definition lives at
`.claude/agents/data-analyst.md` (Claude Code discovers it there); everything it uses
lives here.

```
data_analyst_agent/
├── db_context/          # curated DB knowledge base (start at db_context/README.md)
│   └── _raw/            # refreshable ground truth: schemas + verified-query SQL
├── redash_toolkit/
│   ├── redash_client.py     # Redash API client + CLI (the agent's only Redash access)
│   └── refresh_context.py   # re-pull schemas + query catalog into db_context/_raw/
└── workspace/           # one folder per query task: query.sql + diagnostics.md
```

## Using the agent

### Executable workflow

`ask` performs the complete pipeline and returns SQL,
an unpublished Redash query, exact-result CSV, validation, and manifests:

```powershell
& 'C:\tmp\qbr-python\runtime\python.exe' data_analyst_agent/analyst.py ask `
  --task weekly-self-serve-changes-sbt `
  --prompt "For client 1388 from 2026-04-01 to 2026-06-30, generate a weekly trend for self serve changes SBT. Produce SQL and CSV."
```

Known metrics use certified templates. Previously unseen requests use a constrained
context synthesizer: it selects only retrieved physical tables/columns, adds filters
and aggregations inferred from the prompt, then runs the same read-only grounding and
Redash execution checks. Missing client/date scope is allowed for all-client or
all-time questions; the generated SQL and manifest record that scope explicitly.
Materially ambiguous hotel-contract rules still require clarification because they
change the business meaning, not merely the SQL shape. Add `--publish` only when you
explicitly want a passing draft published.

The framework now creates a compact, persisted task before SQL generation:

```powershell
& 'C:\tmp\qbr-python\runtime\python.exe' data_analyst_agent/analyst.py init `
  --task my-query `
  --prompt "For client 1388 ..."
```

This writes `request.md`, `spec.json`, `context.json`, and `run_manifest.json` under
`workspace/<task>/`. The context engine retrieves a small set of relevant metrics,
tables, join rules, and golden queries rather than loading the full schema/catalog.

Validate generated SQL before any execution:

```powershell
& 'C:\tmp\qbr-python\runtime\python.exe' data_analyst_agent/analyst.py validate-sql `
  --sql-file data_analyst_agent/workspace/<task>/query.sql `
  --context data_analyst_agent/workspace/<task>/context.json
```

Redash query creation is draft-by-default. Publishing is always explicit. Executed
results can be exported with `--csv-output`; the exporter writes a CSV plus a sidecar
manifest containing the immutable Redash result id and SHA-256 hash.

Hotel-contract result artifacts can be checked deterministically with:

```powershell
& 'C:\tmp\qbr-python\runtime\python.exe' data_analyst_agent/validation_engine.py `
  hotel-contract --csv result.csv --output validation.json
```

In a Claude Code session in this repo, ask for a query and mention the analyst agent,
or invoke it explicitly. Give it:

1. **Title** for the query (e.g. `Propel[US] - Weekend Hotel Stays`)
2. **Context you already know** — target DB/tables if any, desired output columns,
   client scope (one/all), time scope
3. **What you need** — the business question

The agent then: reads `db_context/`, checks the verified-query catalog for existing
coverage, runs live diagnostics (schema/enum/volume probes), drafts SQL in
`workspace/<slug>/`, creates the query on Redash (draft), verifies output for test
clients (1388, 1689) + all-clients + multiple periods against verified baselines,
publishes only when checks pass, and reports the query link + local path +
verification evidence.

If your ask is ambiguous, it stops after diagnostics and reports findings + open
questions instead of guessing.

## Maintenance

- Schemas or verified queries changed? `python data_analyst_agent/redash_toolkit/refresh_context.py`
  then fold anything important into the curated MDs.
- New verified pipeline query? It's picked up automatically from `query_config.py`
  on refresh; add caveats to `db_context/verified-queries.md`.
- The agent appends new learnings (enums, join gotchas) to `db_context/*.md` as it
  works — review those diffs occasionally.

## Credentials

Redash URL + API key are read from the same hardcoded constants the rest of the repo
uses (`redash_client.py`, matching `query_config.py` / `.redash_config`).
