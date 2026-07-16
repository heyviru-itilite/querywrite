# Other Redash data sources

## "results" data sources — cross-DB joins (ds=13 Travel-Expense, ds=35 User-API-DB)

Redash **query-results** data sources: they query *other saved queries' cached results*
as tables named `query_<id>`, executed in SQLite.

```sql
-- e.g. verified 5117 (Current ITILITE Card Balance, ds=35):
SELECT ... FROM query_5115 spend JOIN query_5116 bal ON ...
-- 5115 runs on Travel-Slave-DB-2 (USD spend), 5116 on Cards DB (balance)
```

Rules:
- **SQLite syntax** (no `DATE_FORMAT`; use `strftime`; limited functions).
- Parameters do NOT propagate automatically to sub-queries in all Redash versions —
  the verified pattern gives the child queries their own defaults and passes
  `{{ client_id }}` in the parent where supported. Verify with a live run.
- Freshness = the *cached* result of each child query; re-run children first if
  freshness matters.
- Verified users: 5117 `cc_balance_join`, 5120 `cc_gauge` (ds=35),
  5180 customer-segments (ds=35 joining ds=34 results).

## ds=20 Finance-Aggregator (mysql)
Finance rollups. Not used by any verified Propel query; prefer ds=34 for GBV.

## ds=25 IL-Billing (mysql)
ITILITE billing/invoicing internals. Not used by verified queries.

## ds=33 API-Logs (mysql)
API request/response logs — debugging, not analytics.

## ds=36 / ds=37 User-API-Events(-2) (mysql)
USM event streams (login/audit events). Not used by verified queries.

## ds=38 Travel-Integrations (mysql)
Third-party travel integrations. Not used by verified queries.

## ds=40 Compass-Connect (pg)
Compass product connector DB.

## ds=2 Redash-DB, ds=41 QA-DB, ds=45 ASP Hackathon
Redash's own metadata / QA / hackathon sandboxes — never use for client analytics.

---

For any of these: diagnostic loop first (`schema <ds>`, sample rows), and if it becomes
a real source for Propel work, promote it to its own context MD + add it to
`KEY_DATASOURCES` in `refresh_context.py`.
