# Diagnostics — Hotel Contract Negotiation Blind Test v2

## Holdout integrity

Query 5376 and the closely derivative queries 5362 and 5347 were excluded before
context retrieval. The retrieved examples were broader hotel-spend, hotel-city, and
cancellation queries. The normalized request resolved all material assumptions:
property grain, booking transaction date, full end date, historical contracted-rate
exclusion, booking rows only, cancellation exclusion, 15 nights, and 5% savings.

## Static checks

- Read-only statement: pass.
- Tables grounded in datasource 3 schema: pass.
- Expected parameters (`client_id`, `start_date`, `end_date`): pass.
- CTE aliases correctly separated from physical tables: pass.
- Draft-only Redash lifecycle: pass; query 5871 remains unpublished.

## Live results

| Client | Period | Rows | Result | Validator |
|---|---|---:|---|---|
| 1388 | 2026-04-01 to 2026-06-30 | 0 | No true >=15-night opportunity | Pass |
| 1689 | 2026-04-01 to 2026-06-30 | 31 | Exact CSV result id 11695109 | Pass with 3 source-city warnings |
| 1689 | 2026-01-01 to 2026-03-31 | 34 | Second-period control | Pass with 1 source-city warning |
| 1388 | 2023-01-01 to 2023-03-31 | 0 | Empty-period control, result id 11695091 | Pass |

The deterministic validator checks required columns, unique city/property grain,
minimum nights, positive bookings/spend, and exact 5% arithmetic. Q2 client 1689 CSV
SHA-256: `9edda12dbf638a8533207b7c9211bd74d3aafda200f6cfe00f7f7dac86514df3`.

## Independent reconciliation and query 5376 defect

The saved control query 5376 returned one client-1388 opportunity:
Staybridge Suites, Montgomery, 168 nights, $47,096.84 spend, $2,354.84 savings.
Booking-grain probes showed the actual period population was one booking (`BZI6`),
6 nights, $1,682.03. Its direct `booking_data` join matched 28 rows:

| Measure | Booking-grain truth | After join | Multiplier |
|---|---:|---:|---:|
| Rows | 1 | 28 | 28x |
| Nights | 6 | 168 | 28x |
| Spend | $1,682.03 | $47,096.84 | 28x |

Therefore the new query's zero-row result for client 1388 is correct under the
15-night rule. Matching query 5376 would reproduce a known data error. The reusable
warning is recorded in `db_context/live-findings.md` and `knowledge/joins.json`.

## Remaining data-quality warning

Three client-1689 Q2 rows contain generic source values (`United States` or `Florida`)
in the city column. The framework preserves these values and reports warnings because
no verified city-correction mapping currently exists. They do not break query grain
or arithmetic, but a future semantic cleanup layer should map them from a trusted
hotel/property reference rather than guessing.

## Verdict

The generated SQL and CSV pipeline pass the technical holdout. The Redash query stays
in draft because publishing would create a competing definition while production
query 5376 still exists, and because the organization has not yet chosen a policy for
generic city values.
