# Travel-Slave-DB (Redash ds=3)

MySQL read replica of the main ITILITE **travel** application database.
**Identical schema to ds=4 (Travel-Slave-DB-2)** — same 794 tables, including the
`financials.*` and `financial_dashboard.*` schemas documented in
[travel-slave-db-2.md](travel-slave-db-2.md). Convention: use ds=3 for
trip-lifecycle / policy / approval / credits queries, ds=4 for financial reporting.

Full table+column dump: `_raw/ds_3_schema.json`.

## Identifier model

- `client.id` = **travel client_id** — the id used everywhere in Propel work
  (e.g. 1388 BZI, 1689 All Star). ≠ USM company id — map via
  [user-api-prod.md](user-api-prod.md).
- `trip.trip_id` (string like the app's trip ref) → `booking_data.trip_id`.
- `staff.id` = traveler/user id within a client; `staff.username` is the login email.

## Core transactional tables (TTR family)

Chain: `trip` → `booking_data` → (`booking_travel` | `booking_accomodation`) and
`booking_data` → `transaction_data` → (`payment_details` | `vendor_financials`).

### trip — one row per trip request (89 cols)
Key columns: `trip_id`, `client_id`, `parent_client_id`, `staff_id` (traveler),
`trip_requester`, `created_at`, `trip_status`, `cost_approval_status`,
`high_cost_approval_status`, `mode`, `round_trip`/`one_way`/`multistop`,
`travel_date_from/to`, `travel_city_from/to`, `accomodation_location`,
`accomodation_date_from/to`, `trip_budget_*` vs `trip_actual_*` (total/travel/
accomodation/cab), `trip_savings`, `personal_booking`,
`approved_rejected_by/at`, `cost_approved_rejected_by/at`.
- `trip.created_at` = trip creation, NOT booking date. For spend/booking dates use
  `transaction_data.date_of_trans` or `financials.*.dateOfTransaction`.
- Status lookup: `trip_status` table (`status_id` → `name`).

### booking_data — one row per booked person×booking (30 cols)
`id` (PK, aka **buid**), `booking_id`, `trip_id`, `client_id`, `first_name`/`last_name`,
`email_id`, `department`, `employee_id`, `is_travel`/`is_accomodation`/`is_cab`,
`created_by`, `date_of_first_trans`, `is_reschedule`, `is_reshop`, `is_pay_by_card`,
`all_trip_leg_id`/`all_trip_leg_uuid`.
- **Join to financials**: `booking_data.booking_id = lc_financial_report.bookingId`.
  ⚠️ NEVER join financials on `trip_id` — trips have multiple bookings and this
  fan-out silently inflates results (this exact bug made query 5364 report ~99%
  car deal-code usage; 5369 with the correct join is the fixed version).
- **SBT (self-serve) logic** (from verified 5538): booking is self-serve when
  `created_by = staff.username` (the traveler booked it) or
  `created_by = 'bookingqueue@itilite.com'`.

### booking_travel — flight/train/bus legs (32 cols)
`buid` FK → `booking_data.id`. `travel_mode`, `travel_type`, `carrier_name`,
`flight_no`, `departure_date_time`, `arrival_date_time`, `travel_from`/`travel_to`,
`class`, `pnr_no`, `ticket_no`, `way_type`, `no_of_stops`, `layover`.

### booking_accomodation — hotel legs (22 cols; note the misspelling, one "m")
`buid` FK → `booking_data.id`. `property`, `name`, `address`, `location`,
`check_in_date`, `check_out_date`, `no_of_nights`, `price_per_night`, `room_type`,
`hotel_unique_id`, `inventory_type`.

### transaction_data — one row per financial transaction (25 cols)
`id` (in practice joined as `td.id = bd.id` in verified SBT query — the tables are
row-aligned), `booking_id`, `type_of_transaction` ('Flight Booking', 'Hotel Booking',
'Flight Cancellation', 'Car Booking', 'Flight Reshop Booking', …), `date_of_trans`,
`payment_mode`, `client_id`, `vendor_id`, `remarks`, `ttr_sl_no` (→ BBT sheet row),
`is_billed`, `verified`.
- **Automation flags** (verified 5538): `remarks` in ('automated booking',
  'automated cancel', 'automated trip fees service charge',
  'automated leg fees service charge', 'automated cancel staff') or
  LIKE '%automated cancellation%' → automated transaction.

### payment_details — money breakdown per transaction (37 cols)
`trans_id` FK → `transaction_data.id`. `basic`, `taxes_others`, `gst`, `pg_charges`,
`discount`, `il_discount`, `cancellation_reschedule_charges`,
`gross_amount_ticket_val_pre_markup`, **`gross_amount_charged_to_customer`** (the
client-facing amount), `service_fees`, `type_of_service_fees`,
`amount_showed_to_customer`, pay-card columns (`pay_card_*`), `is_paid_at_vendor`,
`payment_card_last4`, `is_virtual_card_passed`.

### vendor_financials — vendor-side money (18 cols)
`trans_id` FK → `transaction_data.id`. `commission`, `netcommission`, `tds`,
`net_payable_amount`, `amount_paid`, `transaction_model`, `commission_model`.

### transaction_multicurrency_data (11 cols)
`booking_data_id` FK → `booking_data.id`. `client_currency`, `user_currency`,
`client_exchange_rate`, `amount_in_client_currency`, `amount_in_user_currency`,
`date_of_transaction`. Used when user pays in a different currency than the client's.

## Clients & users

### client (74 cols)
`id`, `name`, `company_name`, **`currency`** (drives USD-vs-INR table choice),
`active`, **`demo`** (exclude `demo=1` from all-client analyses), `timezone`,
`payment_method`, approval config columns (`*_approver_type`, `auto_trip_approval`,
`cost_approval`, `high_cost_approval`), `multicurrency_enable`, `enable_reshop`.

### staff (43 cols)
`id`, `client_id`, `name`, `email`, `username` (login email), `employee_id`,
`department_id`, `client_department`, `designation`, approver columns
(`reporting_manager`, `approver2`, `domestic_cost_approver`, …), `last_login`.

### currency_conversion
`conversion_date`, `currency_code`, `currency_rate`, `enable`. Daily rates
(rate → INR base). Used by verified queries as `usd_rate` CTE:
pick the latest `conversion_date` ≤ transaction date for `currency_code='USD'`.

## Policy & approvals

### Policy config: policy_flight / policy_hotel / car_rental_policy (+ car_rental_budget_types)
Policy JSON in a `policy` column; flags `active = 1 AND deleted = 0`.
- ⚠️ `client_id` in these tables is a **string** — verified queries use
  `CAST(client_id AS UNSIGNED) = {{ client_id }}`.
- "Has enforced policy" test (from 5058): flight
  `JSON_EXTRACT(policy,'$.setup.type') != 'no_limit'`; hotel
  `JSON_EXTRACT(policy,'$.setup[0].type') != 'no_limit'`; car via
  `car_rental_policy` joined to `car_rental_budget_types`.

### out_of_policy_bookings — rich OOP event feed (53 cols)
One row per OOP booking event: `trip_id`, `client_id`, `mode`, `transaction_type`,
`booking_status`, traveler fields, `transaction_date`, `booking_date`, `policy_type`,
`policy_level`, `out_of_policy_flag`, `is_active`, `policy_violation_amount`,
`violation_reason_given`, `approval_required`, `approval_status`,
`total_transaction_amount`, `transaction_currency`, mode-specific detail columns
(airline/cabin_class/from-to, property_name/city/check_in-out), `policy_budget_cap`.

### selected_approval_tier + selected_rule — approval events
Source of truth for approval TAT (replaced `travel_all_trip_approvals`).
From verified 5058: join to `trip`; human approvals exclude
`approved_by_type = 'No Approval required'`; statuses 'Approved'/'Cost Approved';
dedupe per `trip_id` keeping earliest event; TAT =
`TIMESTAMPDIFF(HOUR, trip.created_at, sat.updated_at)` with sanity bounds
`0 < TAT <= 720`; approver email ending `@itilite.com` → "IL Admin" else "Client".
`approval_for`: `after_creating_itinery` → trip itinerary approval,
`selected_option` → trip cost approval.

## Airline credits

### unused_tickets_info (22 cols)
`airline_code`, `airline_name`, `sector_code`, `currency`, **`credit_value`**,
`change_fee`, `expiry_date`, `status`, `trip_id`, `client_id`, `staff_id`,
`applied_trip` (credit consumed on this trip), `bkng_id`/`prev_bkng_id`.
Powers 5121/5141/5142 (credits detail/expiry/per-airline).

## Feedback / NPS

### feedback (16 cols)
`client_id`, `staff_id`, `trip_id`, `buid`, `is_hotel`, `name` (property),
`rating`, `remarks`, `fb_complete`, `fb_status`, `check_in_date/out`.
NPS queries (5062/5328) build on this + trip joins.

## Leg-level views

`all_trips` (27 cols: `leg_uuid`, `leg_type`, `start_date`, `from_iata`/`to_iata`,
`internal_trip_type`, `status`, `trip_base_id`) and reporting views
`allTripsViewBaseNew` / `allTripsNew_V1` — used by some older insight queries;
prefer the TTR chain or `financials.*` for anything money-related.

## Gotchas checklist (ds=3)

1. Join financials via `bookingId`, never `trip_id` (fan-out).
2. `booking_accomodation` — misspelled, one "m".
3. Policy tables: `client_id` is a string → CAST.
4. Exclude `client.demo = 1` (and USM test/churned) in all-client scans.
5. `trip.created_at` ≠ booking date.
6. `LEFT JOIN booking_travel/booking_accomodation` both off `buid` — a booking row
   matches only one of them; don't inner-join both.
7. Currency: check `client.currency` before summing amounts across clients.
