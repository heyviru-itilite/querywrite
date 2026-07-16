# ITILITE Database Context — Index

Curated knowledge base for writing accurate Redash queries against ITILITE databases.
Built for the **Data Analyst Agent** (`.claude/agents/data-analyst.md`), but useful to any session.

## How accuracy is layered

1. **Curated MD files** (this folder) — table semantics, join keys, canonical filters,
   live-verified enum values, and known gotchas. Human-maintained; highest signal.
2. **Raw dumps** (`_raw/`) — machine-readable ground truth pulled from Redash:
   - `ds_<id>_schema.json` — every table + column for the key data sources
   - `queries.json` — id, name, data source, params, referenced tables, and full SQL
     of all 131 catalogued queries (the ~52 pipeline-verified ones plus everything named Propel)
   - Refresh with: `python data_analyst_agent/redash_toolkit/refresh_context.py`
3. **Live verification** — static docs go stale. Before finalizing any query, ALWAYS
   re-verify column existence, enum values, and row counts with diagnostic queries via
   `python data_analyst_agent/redash_toolkit/redash_client.py run-adhoc <ds> --sql "..."`.

## Redash

- URL: `https://analytics1.itilite.net`
- API access: `data_analyst_agent/redash_toolkit/redash_client.py` (datasources / schema / query-get /
  catalog / run-adhoc / run-query / query-create / query-update)
- Query URL format: `https://analytics1.itilite.net/queries/<id>`

## Data source map (live as of 2026-07-11)

| ds ID | Name | Type | Context file | What lives here |
|---|---|---|---|---|
| **3** | Travel-Slave-DB | rds_mysql | [travel-slave-db.md](travel-slave-db.md) | Travel transactional schema: trip, booking_*, transaction_data, policy, approvals, credits |
| **4** | Travel-Slave-DB-2 | mysql | [travel-slave-db-2.md](travel-slave-db-2.md) | **Same server/schema as ds=3.** Convention: financial reporting (`financials.*`, `financial_dashboard.*`) |
| **7** | Expense-Slave-DB | rds_mysql | [expense-slave-db.md](expense-slave-db.md) | Expense product (219 tables) |
| **30** | User-API-Prod | rds_mysql | [user-api-prod.md](user-api-prod.md) | USM: companies, users, product↔company mapping |
| **34** | Finance-API | mysql | [finance-api.md](finance-api.md) | `finance_sheet_data` — finance sheet mirror, GBV source (all-clients segmentation) |
| **44** | Cards Database | pg (Postgres!) | [cards-database.md](cards-database.md) | IL Card accounts, transactions, cashback |
| 13 | Travel-Expense | results | [other-datasources.md](other-datasources.md) | Query-results source (cross-DB joins) |
| 35 | User-API-DB | results | [other-datasources.md](other-datasources.md) | Query-results source (cross-DB joins, SQLite syntax) |
| 20 | Finance-Aggregator | mysql | [other-datasources.md](other-datasources.md) | |
| 25 | IL-Billing | mysql | [other-datasources.md](other-datasources.md) | |
| 33 | API-Logs | mysql | [other-datasources.md](other-datasources.md) | |
| 36/37 | User-API-Events(-2) | mysql | [other-datasources.md](other-datasources.md) | |
| 38 | Travel-Integrations | mysql | [other-datasources.md](other-datasources.md) | |
| 40 | Compass-Connect | pg | [other-datasources.md](other-datasources.md) | |
| 2 / 41 / 45 | Redash-DB / QA-DB / ASP Hackathon | — | [other-datasources.md](other-datasources.md) | Internal / QA — not for client analytics |

**⚠️ ds=3 and ds=4 expose the identical 794-table schema** (verified 2026-07-11: table
sets are byte-identical). Both see the default app schema plus `api.*`, `financials.*`,
and `financial_dashboard.*` cross-schema tables. They are two connections to the same
MySQL replica cluster. Existing convention: trip-lifecycle/policy/approval queries on
ds=3, financial-report queries on ds=4 — but either works if one replica is lagging/slow.

## The verified query catalog

[verified-queries.md](verified-queries.md) — the ~52 production-verified queries powering
the email + QBR deck pipeline, with IDs, data sources, params, and known bugs/timings.
Full SQL of each is in `_raw/queries.json`. **Always check this catalog before writing a
new query** — the logic you need may already exist and be verified.

## Conventions

- **Parameters**: `{{ client_id }}` (required), `{{ start_date }}`, `{{ end_date }}`
  (`YYYY-MM-DD`, usually optional with `COALESCE(...)` defaults). Use Redash
  text parameters, not date-range widgets, to stay consistent with the pipeline.
- **Naming**: client-facing verified queries are named `Propel[US] - <Thing>` /
  `Propel[IN] - <Thing>`; exploratory ones get plain names.
- **Currency**: USD clients' amounts in `financials.lc_*` are already USD; INR clients
  use `financials.financial_report` (INR). `client.currency` (ds=3/4) tells you which.
  `currency_conversion` table has daily rates when conversion is unavoidable.
- **Test clients for verification**: 1388 (BZI, USD), 1689 (All Star Healthcare, USD).
  Exclude `client.demo = 1` and USM `is_test`/`is_churned` companies in all-client scans.
- **Heavy queries**: month-chunk long ranges (the pipeline's `check_data_collection.py`
  does this); `policy_compliance` 5143 runs ~330s and can drop the HTTP connection
  (the toolkit retries); `flight_distance` 5082 runs ~90–113s.
- **Param widgets are NOT auto-detected on create** (verified 2026-07-11): the toolkit's
  `query-create` leaves `options.parameters = []` even when the SQL contains `{{ }}`.
  Set them explicitly via `Redash.update_query(id, options={...})` (Python; the CLI has
  no `--options` flag), mirroring 5137's structure: `client_id` type `text`,
  `start_date`/`end_date` type `date`. Confirm with `query-get`.

## KT source material

`rough notepad.txt` (repo root) holds the original Confluence KT exports:
payments/PCI-proxy schema (§1), flight-pipeline MySQL data layer API_DB/APP_DB (§Chapter 16),
MongoDB data layer (not reachable from Redash), BBT tables for client MIS, TTR tables,
and the Corpay cashback TDD. The relevant, distilled parts are already folded into
these context files.
