# Diagnostics — Propel[US] - Monthly Hotel Spend Trend (SMOKE TEST)

Date: 2026-07-11. Client scope: single client via `{{ client_id }}`; test client 1388 (BZI, USD).
Period under test: 2026-01-01 .. 2026-06-30.

## Context findings

- Verified baseline **5137 (Total Hotel Spend, ds=4)** already produces a monthly hotel
  trend (bookings, nights, avg/night, spend) from `financial_dashboard.dashboard_avg_hotel_cost`.
  This smoke-test query intentionally duplicates that shape per the task directive;
  5137 stays the production query. In a non-smoke-test context the right answer would
  be "use 5137" and stop.
- 5137's header documents why `dashboard_avg_hotel_cost` (insights-website source) is
  preferred over `lc_financial_report` + cancellation-exclusion JOIN (the latter was
  over-excluding ~25%). The *standard filter block* on `lc_financial_report`
  (status='' / transactiontype='Booking' / options != '-' / mis_options='Hotel') does
  NOT have that problem — see cross-check below (delta 0.019%).

## Probe log (all via run-adhoc on ds=4)

1. **Schema**: `financial_dashboard.dashboard_avg_hotel_cost` columns confirmed:
   id, client_id, no_of_nights, total_amount, date_of_transaction, month, year,
   date_last_month, create_datetime, updated_datetime.
2. **Sample rows (1388, Jan 2026)**: sane values; `date_of_transaction` is **DATETIME**
   (e.g. `2026-01-02T10:54:05`) — inclusive `BETWEEN ... '2026-06-30'` drops end-day rows.
   Final query uses `< end_date + 1 day` instead.
3. **Monthly aggregates, 1388, 2026-01..06** (draft ground truth):

   | month | bookings | nights | spend | null nights | null amount |
   |---|---|---|---|---|---|
   | 2026-01 | 22 | 79  | 7,657.61  | 0 | 0 |
   | 2026-02 | 35 | 68  | 11,431.87 | 0 | 0 |
   | 2026-03 | 53 | 111 | 18,422.38 | 0 | 0 |
   | 2026-04 | 57 | 149 | 26,825.43 | 0 | 0 |
   | 2026-05 | 45 | 105 | 22,322.32 | 0 | 0 |
   | 2026-06 | 62 | 95  | 20,630.94 | 0 | 0 |
   | **Total** | **274** | **607** | **107,290.55** | | |

4. **Volume / date range**: 1388 → 704 rows total, min 2024-04-03, max 2026-07-08;
   **0 rows on 2026-06-30** (so end-day boundary can't cause a 1388 delta vs 5137).
   1689 → 3,437 rows, min 2025-04-03; **23 rows on 2026-06-30 worth $15,720.54** and
   **6 rows on 2026-06-29 worth $4,589.80**, none timestamped exactly midnight
   (boundary-delta demonstration client).
5. **Quality**: 1388 H1-2026 → 4 rows with total_amount <= 0 ($0 bookings, kept to match
   5137 methodology); 0 rows with no_of_nights <= 0; 0 duplicate ids.
6. **Independent cross-check** — `financials.lc_financial_report`, standard filter block,
   `mis_options='Hotel'`, 1388, 2026-01..06:

   | month | fr rows | fr spend | dash rows | dash spend | delta |
   |---|---|---|---|---|---|
   | 2026-01 | 22 | 7,637.61  | 22 | 7,657.61  | +$20.00 dash |
   | 2026-02 | 35 | 11,431.87 | 35 | 11,431.87 | 0 |
   | 2026-03 | 53 | 18,422.38 | 53 | 18,422.38 | 0 |
   | 2026-04 | 57 | 26,825.43 | 57 | 26,825.43 | 0 |
   | 2026-05 | 46 | 22,322.32 | 45 | 22,322.32 | +1 fr row, $0 |
   | 2026-06 | 63 | 20,630.94 | 62 | 20,630.94 | +1 fr row, $0 |
   | **Total** | 276 | **107,270.55** | 274 | **107,290.55** | **+$20.00 (0.019%)** |

   Deltas: a $20 Jan amount difference and two extra $0 fr lines — well under 1%.
7. **Draft SQL live test** (literals, `scratch_literal_1388.sql`): recursive month-spine
   CTE runs fine on the ds=4 MySQL; output matched probe #3 exactly, avg/night computed
   correctly (e.g. 2026-06: 20,630.94 / 95 = 217.17).

## Redash draft query

- **Query id 5862** (DRAFT — left unpublished per task): https://analytics1.itilite.net/queries/5862
- ds=4, name `Propel[US] - Monthly Hotel Spend Trend (SMOKE TEST)`.
- **Gotcha**: `query-create` did NOT auto-detect `{{ }}` params (`options.parameters`
  came back `[]`). Fixed via the toolkit's `Redash.update_query(..., options=...)`,
  mirroring 5137's structure (client_id: text; start_date/end_date: date).
  `query-get` confirms is_draft=true and all 3 params present.

## Verification log (all via run-query, live 2026-07-11)

### Check 1 — Primary period: 1388, 2026-01-01..2026-06-30 — 5862 vs baseline 5137

| month | 5862 bookings | 5137 bookings | 5862 spend | 5137 spend | 5862 avg/night | 5137 avg/night |
|---|---|---|---|---|---|---|
| 2026-01 | 22 | 22 | 7,657.61  | 7,657.61  | 96.93  | 96.93  |
| 2026-02 | 35 | 35 | 11,431.87 | 11,431.87 | 168.12 | 168.12 |
| 2026-03 | 53 | 53 | 18,422.38 | 18,422.38 | 165.97 | 165.97 |
| 2026-04 | 57 | 57 | 26,825.43 | 26,825.43 | 180.04 | 180.04 |
| 2026-05 | 45 | 45 | 22,322.32 | 22,322.32 | 212.59 | 212.59 |
| 2026-06 | 62 | 62 | 20,630.94 | 20,630.94 | 217.17 | 217.17 |
| **Total** | **274** | **274 (period widget)** | **107,290.55** | **107,290.55 (period widget)** | | |

5137 period widgets: Period Hotel Bookings 274, Period Room Nights 607,
Period Total Hotel Spend 107,290.55, Period Avg/Night 176.76. **VERDICT: PASS — exact match, 0.00% delta.**

### Check 2 — Second period: Q2 2026 (2026-04-01..2026-06-30), 1388

| source | bookings (Apr/May/Jun) | period spend |
|---|---|---|
| 5862 | 57 / 45 / 62 = **164** | 26,825.43 + 22,322.32 + 20,630.94 = **69,778.69** |
| 5137 | 57 / 45 / 62; Period Hotel Bookings **164** | Period Total Hotel Spend **69,778.69** |

Per-month spend and avg/night identical on every row. **VERDICT: PASS — exact match.**

### Check 3 — Second client: 1689 (All Star), Q2 2026 — boundary-delta demonstration

| source | Apr | May | Jun | Q2 total |
|---|---|---|---|---|
| 5862 bookings | 311 | 410 | 339 | **1,060** |
| 5137 bookings | 311 | 410 | 316 | **1,037** |
| 5862 spend | 368,346.53 | 477,221.30 | 334,247.48 | **1,179,815.31** |
| 5137 spend | 368,346.53 | 477,221.30 | 318,526.94 | **1,164,094.77** |

Delta = +23 bookings / +$15,720.54 (+1.35%), **exactly** the 23 rows timestamped on
2026-06-30 (probe #4): 5137's inclusive `BETWEEN ... AND '2026-06-30'` keeps only
rows <= '2026-06-30 00:00:00' and none are midnight-exact, so it drops the whole end
day; 5862 deliberately includes it. Apr and May match exactly.

Isolation sub-check: **5862 with end_date=2026-06-29** returns June = 316 / 318,526.94 /
165.55 — byte-identical to **5137 with end_date=2026-06-30**. And 5137 with
end_date=2026-06-29 returns 310 / 313,937.14, short of 5862 by exactly the 6 rows /
$4,589.80 timestamped 2026-06-29 (probe #4). The two queries agree perfectly modulo
the documented one-day end-boundary shift. **VERDICT: PASS — delta explained to the cent.**

### Check 4 — Empty period: 1388, 2023-01-01..2023-03-31 (client's data starts 2024-04)

5862 returns 3 rows (2023-01, 2023-02, 2023-03) with bookings=0, spend=0.00,
avg_rate_per_night=0.00 — no error, no NULLs. **VERDICT: PASS.**

### Check 5 — Quality

- No NULL nights/amounts in test period (probe #3); no duplicate ids (probe #5).
- Single-table aggregation — no join fan-out possible; month-spine LEFT JOIN is 1:1
  by construction (spine month is unique, hotel_monthly is grouped by month).
- Currency: 1388 and 1689 are USD clients; amounts native-currency, no conversion.
- Independent source cross-check (lc_financial_report): 0.019% delta (probe #6).

## Caveats

- 5862 (correctly) includes the full end day; baseline 5137 does not. For clients with
  end-date bookings the two differ by exactly those bookings (Check 3). If strict
  5137 parity is ever required, pass end_date minus 1 day to 5862.
- $0 bookings count toward `hotel_bookings` (matches 5137/insights methodology).
- Left in **DRAFT** per task instructions — do not publish without review; it overlaps
  with production 5137.
