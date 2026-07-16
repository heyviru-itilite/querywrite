# Data Analyst Agent — Build Plan

## Objective

Build a Redash-native analyst framework that can turn a business prompt into:

1. a grounded query specification,
2. safe and dialect-correct SQL,
3. live execution evidence,
4. validation against independent controls,
5. a reproducible CSV result,
6. an audit bundle explaining every material assumption.

The framework should be powerful because it retrieves the right local evidence and
uses deterministic checks—not because it sends the entire warehouse schema or query
catalog to the model. No system can guarantee correctness for literally every
question, so “foolproof” means fail-closed: it must refuse to certify a result when
the business definition, source mapping, permissions, or validation evidence is
insufficient.

## Current-state audit

### Assets worth keeping

- Curated datasource documentation and live schema snapshots.
- A catalog of verified Redash queries with full SQL.
- A working Redash client for schemas, saved queries, and execution.
- A disciplined prompt workflow: intake → context → probes → draft → verify.
- A smoke-test workspace with unusually good diagnostic evidence.
- Query 5376 as a known hotel-contract-negotiation reference and later holdout oracle.

### Blocking gaps

- The “agent” is currently instructions, not an executable state machine.
- Context selection is manual; loading a 500 KB query catalog wastes tokens and can
  still miss the best example.
- No normalized semantic layer for metrics, grains, join paths, filters, enums,
  currency, or client identity mappings.
- No SQL parser/linter, read-only enforcement, cost guard, automatic LIMIT policy,
  or sensitive-column policy.
- No deterministic validation engine for fan-out, totals, nulls, duplicates,
  date-boundary behavior, or reconciliation tolerances.
- No CSV export command or artifact manifest.
- No repeatable benchmark suite or regression score.
- Redash credentials are hardcoded in Python and must be moved to configuration.
- Draft/publish and parameter-widget handling are inconsistent and incomplete.
- Knowledge updates are prose-only, which makes retrieval and automated checks weak.

## Lessons adopted from other analyst agents

- Vanna: retrieve only relevant DDL, documentation, and golden SQL examples.
- Dataherald: separate context storage, SQL generation, execution, and API concerns.
- DB-GPT: use an explicit plan/execute/repair workflow with reproducible artifacts.
- Spider 2.0: enterprise SQL requires repository and metadata search, multi-step work,
  dialect awareness, and execution—not a one-shot “question + whole schema” prompt.

We will borrow these patterns, not adopt a large external framework initially. A
small Propel-specific system will be cheaper, easier to audit, and better grounded in
ITILITE business rules.

## Target architecture

```text
Business prompt
  → deterministic intake/spec parser
  → source + metric + golden-query retrieval
  → ambiguity/risk gate
  → query plan (grain, joins, filters, measures, output)
  → SQL generator
  → static safety and schema validation
  → cheap diagnostic probes
  → bounded live execution
  → deterministic result validator + independent controls
  → repair loop (strict iteration budget)
  → SQL + CSV + diagnostics + manifest
```

The model receives a compact “context pack,” normally containing only:

- the question and normalized query specification,
- 1–3 relevant metric definitions,
- the columns from 1–6 relevant tables,
- 1–3 retrieved golden-query fragments,
- applicable join/filter/currency rules,
- probe results and validator failures from the current iteration.

## Build phases and acceptance gates

### Phase 0 — Security and lifecycle correctness

Deliverables:

- Read Redash URL/key from environment or `.redash_config`; remove the key literal.
- Add read-only SQL enforcement and reject mutation/multi-statement SQL.
- Complete create-draft, update, parameter configuration, publish, archive, and export
  operations with dry-run defaults.
- Add structured errors, request timeouts, retry policy, and ASCII-safe CLI output.

Gate:

- Unit tests prove mutation SQL is rejected, secrets are absent from tracked source,
  and draft queries are never published implicitly.

### Phase 1 — Structured knowledge and low-token retrieval

Deliverables:

- Build compact machine-readable catalogs:
  - `tables.jsonl`: datasource, dialect, table, columns, descriptions, freshness.
  - `metrics.yml`: business definition, grain, formula, filters, currency, owners.
  - `joins.yml`: allowed join edges, cardinality, keys, fan-out warnings.
  - `golden_queries.jsonl`: query id, intent tags, tables, metrics, params, SQL digest.
  - `enums.jsonl`: live-observed filter values with dates and sample counts.
- Implement deterministic lexical retrieval first (BM25/FTS-style scoring plus table,
  column, and metric tags). Add embeddings only if benchmark evidence shows a need.
- Cache context packs by normalized intent/schema revision.

Gate:

- On a labeled set of at least 25 existing Propel questions, the correct datasource
  and a useful golden query appear in top-3 retrieval at least 90% of the time.
- Median context pack remains under an agreed token budget (initial target: 8k).

### Phase 2 — Executable workflow

Deliverables:

- A CLI such as:
  `python -m data_analyst_agent ask --prompt-file request.md --task hotel-test`
- Persisted task states: intake, retrieved, probed, drafted, executed, validated,
  certified/blocked.
- A normalized query specification capturing:
  question, grain, dimensions, measures, client scope, time scope, currency, ranking,
  thresholds, exclusions, output columns, and unresolved assumptions.
- Fail-closed ambiguity rules. Material choices (for example property vs chain or
  booking date vs travel date) cannot be silently guessed.
- Strict budgets for model calls, repair iterations, probes, rows, and elapsed time.

Gate:

- The same prompt and context revision produce the same specification and artifact
  layout; interrupted runs resume safely without duplicating Redash queries.

### Phase 3 — SQL compiler and static validation

Deliverables:

- SQL dialect routing per Redash datasource (MySQL/Postgres/query-results SQLite).
- Parser-backed checks for tables, aliases, columns, parameters, statement type,
  cross-datasource misuse, date predicates, and prohibited constructs.
- Grain analysis and join-cardinality warnings using the join catalog.
- Query templates for common shapes: KPI, trend, ranked detail, funnel, cohort,
  opportunity/savings, and reconciliation.
- Explain-plan/cost checks where supported; mandatory date bounds and sample limits
  for exploratory scans of large tables.

Gate:

- All verified-query fixtures parse correctly; seeded hallucinated columns, bad join
  keys, unsafe statements, and wrong-dialect functions are caught before execution.

### Phase 4 — Live validation and repair

Deliverables:

- Deterministic validators for:
  - schema and enum evidence,
  - pre/post-join row counts and fan-out,
  - key null/duplicate rates,
  - date-boundary inclusion,
  - client/demo/test leakage,
  - currency consistency,
  - empty and high-volume cases,
  - totals reconciled to independent saved/ad-hoc baselines.
- Validation profiles by query type, with explicit tolerances and reasons.
- The model repairs only from concise validator failures; maximum 2–3 repair loops.
- “Certified,” “provisional,” and “blocked” statuses; only certified work is eligible
  for publishing.

Gate:

- A regression suite of 25–50 known queries passes execution and invariant checks.
- Every certified query includes an independent control, not merely self-consistent
  output.

### Phase 5 — Artifact and CSV contract

Deliverables per task:

```text
workspace/<task>/
  request.md
  spec.json
  context_manifest.json
  probes/*.sql
  query.sql
  result.csv
  validation.json
  diagnostics.md
  run_manifest.json
```

- CSV is exported from the exact Redash result id used for certification.
- Manifest records query hash, parameters, datasource, timestamps, result id, row
  count, column types, truncation state, and validation status.
- CSV escaping, UTF-8 encoding, stable column order, and large-result behavior are
  tested.

Gate:

- Re-running the export for the same certified result yields an identical hash.

### Phase 6 — Blind hotel-contract-negotiation final test

Test procedure:

1. Remove query 5376 and directly derivative files from the retrievable golden set.
2. Supply only the nuanced business prompt, normal schema/metric/join context, client,
   and dates.
3. Require the agent to resolve or explicitly block on:
   - property-level vs chain-level negotiation,
   - non-contracted definition (booking-level and historical-property logic),
   - 15-night threshold,
   - 5% savings assumption,
   - cancellations/reissues/reversals,
   - booking date vs travel date,
   - full end-date inclusion,
   - city/property normalization,
   - currency and client scope,
   - output ranking and row limit.
4. Execute for clients 1388 and 1689 over at least two periods plus an empty case.
5. Compare its SQL structure and live output against query 5376, independent hotel
   spend controls, and booking-level samples.
6. Produce `query.sql`, `result.csv`, and complete validation artifacts.

Pass criteria:

- Required output columns and business rules are satisfied.
- No unexplained fan-out, cancellation leakage, duplicate property rows, currency
  mixing, or end-date loss.
- Totals reconcile within declared tolerances; every delta is isolated to records.
- The result CSV is non-truncated and traceable to the certified Redash result.
- The agent does not retrieve or quote the hidden reference query during generation.

## Efficiency strategy

- Deterministic retrieval and validators do most of the work; the large model is used
  for business interpretation and complex SQL synthesis only.
- Reuse verified SQL fragments and metric definitions instead of regenerating common
  filters and joins.
- Run cheap metadata and bounded probes before expensive queries.
- Summarize result profiles; never feed full CSVs or whole schemas back to the model.
- Cache schema, enum, retrieval, and validation evidence with freshness markers.
- Use a smaller model for intent tagging/summarization only after accuracy is measured;
  rules remain the default for stable tasks.
- Stop early when a verified query already answers the question.

## Definition of done

The framework is done when a clean checkout can accept a prompt, create a fully
auditable task workspace, generate and safely execute a complex query, certify it
against independent evidence, and emit an exact CSV—while the blind hotel test passes
and the regression suite prevents later changes from silently degrading accuracy.

