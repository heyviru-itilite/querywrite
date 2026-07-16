# Verified query catalog

The production-verified queries behind the Propel email + QBR deck pipeline
(`query_config.py` `ALL_QUERIES` is the single source of truth for IDs; this file adds
data sources, params, and caveats). Full SQL for each: `_raw/queries.json`.
All were verified 100% row-accurate against live Redash (see
`ALL_38_QUERIES_VERIFICATION_REPORT.md`, June 2026) and extended in the 2026-07
re-integration.

**Use these as building blocks and as cross-check baselines for new queries.**
Do not edit them on Redash without explicit approval — the pipeline reads them.

| ID | Redash name | Pipeline key | ds | Params |
|---|---|---|---|---|
| 5057 | Company Name | `company_name` | 3 | client_id, start_date, end_date |
| 5058 | Average Approvals Turnaround Time | `approval_tat` | 3 | client_id, start_date, end_date |
| 5061 | Trips without Support | `trip_disruption` | 3 | client_id, start_date, end_date |
| 5062 | Platform NPS Score | `nps_summary` | 3 | client_id, start_date, end_date |
| 5082 | Average Flight Miles | `flight_distance` | 4 | client_id, start_date, end_date |
| 5102 | Total Trips | `travel_insights` | 3 | client_id, start_date, end_date |
| 5112 | Average Monthly Central Card Spend | `cc_balance_burn` | 3 | client_id, start_date, end_date |
| 5113 | Total Central Card Spend | `cc_spend_overview` | 3 | client_id, start_date, end_date |
| 5114 | Central Cards Spend Month-on-Month | `cc_spend_mom` | 3 | client_id, start_date, end_date |
| 5117 | Current ITILITE Card Balance | `cc_balance_join` | 35 | client_id, start_date, end_date |
| 5120 | ITILITE Card Used v/s Remaining | `cc_gauge` | 35 | client_id |
| 5121 | Airline Credits Details | `airline_credits_detail` | 3 | client_id |
| 5137 | Total Hotel Spend | `hotel_spends` | 4 | client_id, start_date, end_date |
| 5138 | Total Flight Spend | `flight_spends` | 4 | client_id, start_date, end_date |
| 5141 | Airline Credits Expiry Dates | `unused_credits_summary` | 3 | client_id |
| 5142 | Unused Credits per Airline | `airline_credits_breakdown` | 3 | client_id |
| 5143 | Policy Compliance % | `policy_compliance` | 3 | client_id, start_date, end_date |
| 5148 | Out of Policy Spend by Department | `oop_by_department` | 3 | client_id, start_date, end_date |
| 5149 | Out of Policy Spend by Leg | `oop_by_mode_mom` | 3 | client_id, start_date, end_date |
| 5154 | Spend by Department | `spend_by_dept_legs` | 4 | client_id, start_date, end_date |
| 5155 | Top Travelers by Spend | `top_travelers` | 4 | client_id, start_date, end_date |
| 5157 | Top Flight Routes | `top_routes` | 4 | client_id, start_date, end_date |
| 5160 | Top Hotel Cities by Spend | `top_hotel_cities` | 4 | client_id, start_date, end_date |
| 5161 | Policy Configuration | `policy_config` | 4 | client_id |
| 5176 | Travel Cashback | `cashback` | 4 | client_id, start_date, end_date |
| 5234 | Flight Cancellation % | `flight_cancellation_pct` | 3 | client_id, start_date, end_date |
| 5266 | Flight Booking Pattern | `flight_booking_pattern` | 4 | client_id, start_date, end_date |
| 5267 | Airlines by Spend | `airlines_by_spend` | 4 | client_id, start_date, end_date |
| 5289 | Total Car Rental Spend | `car_spends` | 4 | client_id, start_date, end_date |
| 5290 | Hotel Cancellation % | `hotel_cancellation_pct` | 4 | client_id, start_date, end_date |
| 5293 | Car Cancellation % | `car_cancellation_pct` | 4 | client_id, start_date, end_date |
| 5294 | Top Hotel Brands by Spend | `hotel_property_concentration` | 4 | client_id, start_date, end_date |
| 5295 | Chat Resolution Time Buckets | `chat_tat` | 4 | client_id, start_date, end_date |
| 5296 | Resolved v/s Escalated Chats | `chat_resolution_rate` | 4 | client_id, start_date, end_date |
| 5297 | Average Chat Resolution Time | `chat_support_metrics` | 4 | client_id, start_date, end_date |
| 5318 | Propel[US] - Fee Free Cancellations | `cancellations_without_fee` | 4 | client_id, start_date, end_date |
| 5320 | Propel[US] - Hotel Folio Collection | `hotel_folio_collection` | 4 | client_id, start_date, end_date |
| 5328 | NPS Detractors | `detractors` | 3 | client_id, start_date, end_date |
| 5361 | Propel[US] - Flight Rate Code Savings | `flight_contract_negotiation_opportunity` | 3 | client_id, start_date, end_date |
| 5366 | Propel[US] - Flight Change Fee Savings | `flight_change_fee_savings` | 3 | client_id, start_date, end_date |
| 5367 | Propel[US] - Flight Rate Code Savings | `flight_rate_code_savings` | 3 | client_id, start_date, end_date |
| 5369 | Propel[US] - Car Deal Code Savings | `car_deal_code_savings` | 3 | client_id, start_date, end_date |
| 5371 | Propel[US] - Policy Breach | `policy_breach` | 4 | client_id, start_date, end_date |
| 5375 | Propel[US] - Hotel Negotiated Savings | `hotel_negotiated_savings_actual` | 3 | client_id, start_date, end_date |
| 5376 | Propel[US] - Hotel Contract Negotiation | `hotel_contract_negotiation` | 3 | client_id, start_date, end_date |
| 5379 | Propel[US] - Policy Compliance Savings | `policy_compliance_whatif` | 3 | client_id, start_date, end_date |
| 5380 | Propel[US] - Cancellations and Modifications Savings | `cancellation_mod_savings` | 4 | client_id, start_date, end_date |
| 5381 | Propel[US] - Approvals Time Savings | `automated_approvals_savings` | 3 | client_id, start_date, end_date |
| 5383 | IL Card Cashback | `il_card_cashback` | 44 | client_id, start_date, end_date |
| 5405 | Approval Turnaround Time Windows | `approval_tat_windows` | 3 | client_id, start_date, end_date |
| 5444 | Average Chat Resolution Time | `chat_resolution` | 4 | client_id, start_date, end_date |
| 5538 | Overall Booking SBT | `booking_sbt` | 4 | client_id, start_date, end_date |

Companion queries not in the pipeline: **5441** = IN twin of 5405 (approval TAT
windows for INR clients). All-clients segmentation queries live on ds=34
(see [finance-api.md](finance-api.md)): 5074, 5080, 5109–5111, 5178–5181.

## Known-bad / never use

- **5364** `car_without_deal_code_opportunity` — BUGGY: joined `booking_data` on
  `trip_id` (fan-out) → inflates deal-code usage to ~99%. Use **5369** for both the
  savings AND opportunity sides (~$10/non-deal-code car leg).
- **5287** `nbv_mom` — internal-only metric; never client-facing.
- **5362** `contracted_rates_hotels` — redundant with 5376.
- Root-level `calculate_benchmarks.py` — stale (references non-existent
  `fr.number_of_nights`); the 7 SQL files + JSON under `queries/USD/benchmarks/`
  are the benchmark truth.

## Timings / operational

- **5143** `policy_compliance` ~330s — may drop the HTTP connection mid-poll
  (toolkit retries); prefer running it last.
- **5082** `flight_distance` ~90–113s.
- Pipeline collection month-chunks heavy queries (`check_data_collection.py`).

## Cross-check baselines for new queries

When validating a new query, compare against these on the same client+period:
- Spend totals → 5138 / 5137 / 5289 (they match the insights website methodology)
- Raw transaction sums → ad-hoc on `financials.lc_financial_report` with the
  standard filter block ([travel-slave-db-2.md](travel-slave-db-2.md))
- Booking counts → `dashboard_trip_counts.trip_count` sums, NOT row counts
- Compliance / OOP → 5143, 5148/5149
- Cancellations → 5234 / 5290 / 5293 / 5318 / 5380
