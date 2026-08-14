# Travel-Slave-DB-2 (Redash ds=4)

**Same MySQL server/schema as ds=3** ([travel-slave-db.md](travel-slave-db.md)) — a second
replica connection. Convention: financial-reporting queries run here. This file documents
the **`financials.*`** and **`financial_dashboard.*`** schemas — the authoritative money
layer for client-facing reporting.

Full table+column dump: `_raw/ds_4_schema.json`.

## The authoritative transaction source

> **`financials.lc_financial_report` + `financials.lc_travel_details` is the preferred,
> most accurate source for transaction-level spend queries** (user-confirmed; the whole
> Propel email/QBR pipeline is built on it). Prefer it over `financial_dashboard.*`
> except where trip-count denominators matter (see below).

### USD vs INR clients — twin table sets

| Client currency | Financial report | Travel details |
|---|---|---|
| USD ("LC") | `financials.lc_financial_report` (50 cols) | `financials.lc_travel_details` (45 cols) |
| INR | `financials.financial_report` (62 cols — extra: commission, markup, estimated fares, GST splits) | `financials.travel_details` (45 cols) |

Data arrives from the finance Google Sheets via cron (BBT process — see KT). Check
`client.currency` (same server) to pick the right set. Amounts are in the **client's
native currency** — no conversion needed for USD clients.

### financials.lc_financial_report (`fr`) — one row per billing line

Key columns:
- `fr.seqNumber` — unique billing sequence number, **join key** to `lc_travel_details`
- `fr.companyId` — travel client_id; `fr.companyName`
- `fr.tripId`, `fr.bookingId` — join to app tables via
  `booking_data.booking_id = fr.bookingId` (⚠️ never via trip_id — fan-out)
- `fr.mis_options` — booking mode label; `fr.transactiontype` — transaction class
- `fr.options` — raw option; **exclude `options = '-'`** (empty rows)
- `fr.dateOfTransaction` — use for all date filtering
- `fr.total_transaction_amount` — amount in client's native currency
- `fr.amount` — total charged; `fr.service_fees` / `fr.net_service_fees` / `fr.gst_on_service_fees`
- `fr.status` — **`''` (empty string) = active transaction row.** Non-empty values are
  informational labels, not cancellation markers (live-verified 2026-07-11, Apr–Jul 2026:
  `''` 57,231 rows; 'Payment Received' 2,442; rest are labels like 'PAH Charge', 'Cashback')
- `fr.paymentMode`, `fr.vendor`, `fr.entity`, `fr.ttr_sl_no` (→ TTR/BBT row),
  `fr.merchant`, `fr.payment_card_last4`, `fr.is_automated`

**Live-verified enums** (2026-07-11, transactions ≥ 2026-04-01, counts in parentheses):

| `mis_options` | `transactiontype` |
|---|---|
| Flight (18,306) | Booking |
| Service Fees (13,262) | Service Fees |
| Hotel (10,491) | Booking |
| Cab Booking (6,101) | Booking |
| Seat Charges (2,742) | Seat Charges |
| '' (2,440) | Recharge |
| Flight Cancellation (1,965) | Cancellation |
| Hotel Cancellation (1,486) | Cancellation |
| Flight Reissue (1,403) | Reissue |
| Cab Cancellation (1,162) | Cancellation |
| Flight Reshop Cancellation / Service / Rebooking (~100 ea) | Reshop |
| Baggage Charges (58) | Baggage Charges |
| CC Auth Charge for Hotel bookings (57) | Auth |
| Cashback (36) | Cashback |
| Hotel invoice collection service (31) | Invoice |
| rare: Seat Charges Cancellation, Monthly IATA Fees, PG Charges, Hotel Other Services, Service Fees Reversal, MICE | |

⚠️ Note: **car mode is `'Cab Booking'`, not `'Car'`**; there is no
'Train'/'Bus' in recent USD data. Bbooking-mode filters must match these exact strings.

**Standard filter block for spend queries:**
```sql
WHERE fr.companyId       = {{ client_id }}
  AND fr.status          = ''             -- active rows only
  AND fr.transactiontype = 'Booking'      -- bookings only (add 'Reissue' for flight spend numerators)
  AND fr.options        != '-'            -- exclude empty rows
  AND fr.mis_options NOT IN ('Hotel Cancellation','Flight Cancellation',
                             'Cab Cancellation','Train Cancellation','Bus Cancellation')
  AND fr.dateOfTransaction BETWEEN '{{ start_date }}' AND '{{ end_date }}'
```

### financials.lc_travel_details (`td`) — itinerary detail per seqNumber

Join: `fr.seqNumber = td.seqNumber`. Columns:
- Flight: `origin`, `destination`, `airline`, `flightNo`, `airlinePnr`,
  `classOfTravel`, `departureDate/Time`, `arrivalDate/Time`, `typeOfTravel`
  (domestic/international), `onewayReturn`, `ticket_number`
- Hotel: `property`, `city`, `checkInDate`, `checkOutDate`, `totalNights`,
  `ratePerNight`
- People: `employeeName`, `travellerEmail`, `tripCreator`, `tripCreatorEmail`,
  `tripCreatedDate`
- Credits: `unusedCreditApplied`, `unusedCreditChangeFee`,
  `unusedCreditSourceBookingId/TripId`
- ⚠️ There is **no `number_of_nights` on `fr`** — nights live here as `totalNights`
  (a stale benchmarks script died on that).

## financial_dashboard.* — pre-aggregated layer

### financial_dashboard.dashboard_trip_counts
Pre-aggregated per-booking spend with a **`trip_count`** column (can be >1 for group
bookings — multiple travelers on one booking).
- **Why it exists** (from verified 5138): counting rows in `lc_financial_report`
  (one row per leg/booking-line) **underestimates booking counts and inflates
  averages**. For "avg cost per booking" style metrics, use
  `SUM(trip_count)` from here as the denominator — this matches the insights website.
- Columns used: `client_id`, `options` (LIKE '%Flight%' / '%Hotel%' / '%Car%'),
  `amount`, `trip_count`, `transaction_type`, `date_of_transaction`.

### financial_dashboard.dashboard_avg_hotel_cost
Pre-aggregated hotel-cost metrics; used by hotel spend queries (5137).

## Other tables commonly queried on ds=4

- `src_chat_analysis` — support-chat analytics feed; powers 5295/5296/5297/5444
  (resolution time, escalation, chats handled, pre/post-booking split).
- The full app schema (trip, booking_*, client, staff, …) is also visible here —
  ds=4 queries freely join `financials.*` to `booking_data`/`client`
  (e.g. 5538 Booking SBT runs on ds=4 with app tables only).

## Gotchas checklist (ds=4)

1. `fr.status = ''` — the empty string IS the active filter; don't invert it.
2. Mode strings: 'Cab Booking' for cars; match `mis_options` exactly.
3. `options != '-'` to drop placeholder rows.
4. Refunds: `transactiontype = 'Refund'` rows exist — exclude for spend, include
   (negated) for net-spend analyses.
5. Averages need `dashboard_trip_counts.trip_count` denominators, not row counts.
6. `financial_report` (INR) has more columns than `lc_financial_report` (USD) —
   don't assume column parity when porting a US query to IN.
7. Heavy scans: month-chunk long date ranges; the server intermittently drops
   long-poll connections (toolkit retries GETs automatically).
8. `dashboard_avg_hotel_cost.date_of_transaction` is a **DATETIME** (live-verified
   2026-07-11). Inclusive `BETWEEN start AND end` therefore **drops the entire end
   day** (only midnight-exact rows survive) — verified 5137 has this behavior baked
   in (client 1689, end 2026-06-30: 23 bookings / $15,720.54 silently excluded).
   New queries should filter `>= start AND < end + INTERVAL 1 DAY`; expect exactly
   that end-day delta when cross-checking against 5137.
9. Hotel contracted-rate usage must join `booking_data` to
   `financials.lc_financial_report` through `booking_data.trip_id = fr.tripId`.
   Their booking IDs are different namespaces (live example: `BZI` vs `BZI5106`);
   joining `booking_id` makes contracted counts falsely zero. Require
   `bd.is_accomodation = 1` and a nonblank `client_contracted_code` outside
   `('N/A', 'NA')`.
