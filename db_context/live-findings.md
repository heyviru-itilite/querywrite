# Live Analyst Findings

This file records reusable facts found by execution-led agent validation. Each entry
must include the date, exact scope, observed rows, and the practical rule to reuse.

## 2026-07-16 — `booking_data` is not one row per booking

Joining `financials.lc_financial_report` directly to `booking_data` on
`booking_id + client_id` is not inherently safe. `booking_data` can contain multiple
traveler/person rows for one booking.

Live control: client 1388, booking `BZI6`, Q2 2026 had one financial hotel booking row
with 6 nights and $1,682.03. A direct `booking_data` join matched 28 rows and inflated
the aggregate to 168 nights and $47,096.84.

Consequences:

- Query 5376 (`hotel_contract_negotiation`) currently contains this defect and must
  not be treated as a numerical baseline until repaired.
- The inflated 168 nights incorrectly clears its 15-night negotiation threshold;
  the booking-grain truth is 6 nights, so the opportunity should not appear.
- Before joining, reduce `booking_data` to the required booking grain with a
  deterministic grouped/distinct CTE, or use `EXISTS` if only presence is needed.
- Always compare row count and monetary totals before and after this join.

Evidence is stored under
`workspace/hotel-contract-blind-v2/probes/booking_data_fanout.sql`; live Redash result
id: `11695053`.
