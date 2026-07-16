# Expense-Slave-DB (Redash ds=7) — MySQL

Read replica of the ITILITE **Expense** product database. 219 tables.
Full table+column dump: `_raw/ds_7_schema.json`.

No Propel-verified queries exist on this data source yet — travel reporting hasn't
needed it. Documented facts:

- Expense has its own `client_id` namespace: map to USM/travel via
  `product_company_mapping` with `product_id = 2` (see
  [user-api-prod.md](user-api-prod.md)).
- Payments KT (`rough notepad.txt` §1) notes expense-side payment requests carry
  `app_type = 2` in the shared payment-gateway config tables.

**Before writing any query here**: run the diagnostic loop —
`schema 7 --filter <keyword>` to find tables, `DESCRIBE`/sample rows via `run-adhoc 7`,
and verify enum values live. Then extend this file with what you learned.
