# Finance-API (Redash ds=34) — MySQL

Finance-sheet mirror used for **all-clients GBV/segment analyses** (Propel dashboard
"GBV brackets", "customer segments", monthly-trips-all-clients queries: 5074, 5080,
5109–5111, 5178, 5179, 5181).

No schema dump is kept in `_raw/` yet (add ds 34 to `KEY_DATASOURCES` in
`refresh_context.py` if you start using it heavily). Everything below is distilled
from the verified query SQL.

## finance_sheet_data (`fsd`) — the one table that matters

Mirror of the finance Google Sheet (INR-denominated; both IN and US business rolled up
for finance reporting). Columns seen in verified queries:

- `companyId` — travel client_id
- `Date_of_Transaction`
- `` `Gross_Amount__(To_be_charged_to_customer)` `` — GBV per row.
  ⚠️ The column name contains parentheses and a double underscore — **always backtick it**.
- `Status` — **`Status IS NULL` = active row** (non-null = cancelled/adjusted)
- `Test_trip` — exclude test rows: `(Test_trip IS NULL OR Test_trip = '')`

## Canonical GBV pattern (from 5109)

```sql
SELECT fsd.companyId,
       DATE_FORMAT(fsd.Date_of_Transaction, '%Y%m') AS month_sort,
       SUM(fsd.`Gross_Amount__(To_be_charged_to_customer)`) AS monthly_gbv
FROM finance_sheet_data fsd
WHERE fsd.Status IS NULL
  AND (fsd.Test_trip IS NULL OR fsd.Test_trip = '')
  AND fsd.`Gross_Amount__(To_be_charged_to_customer)` > 0
  AND fsd.companyId IS NOT NULL
GROUP BY fsd.companyId, month_sort
```

GBV brackets used in Propel dashboards (INR/month): `<2L`, `2L–10L`, `10L–50L`, `50L+`
(1 lakh = 100,000).

## When to use this vs financials.*

- **This**: cross-client GBV ranking/segmentation, company-level monthly GBV trends.
- **`financials.lc_financial_report`/`financial_report`** (ds=4): anything
  transaction-level, per-mode, per-traveler, or client-facing — it is the more
  accurate, richer source.
