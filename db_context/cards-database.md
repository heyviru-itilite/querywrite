# Cards Database (Redash ds=44) — PostgreSQL

IL Card (Corpay-backed corporate card) product database. 43 tables.
Full dump: `_raw/ds_44_schema.json`.

**⚠️ This is Postgres, not MySQL.** Syntax differences that bite:
- JSON: `attributes->>'travel_client_id'` (not `JSON_EXTRACT`)
- Casts: `CAST(x AS INTEGER)` or `x::int`
- Conditional aggregates: `SUM(x) FILTER (WHERE ...)` works here
- Date math: `date_trunc('month', d)`, `interval '1 month'`

## Linking to travel clients

`client_accounts.attributes` is JSONB carrying **`travel_client_id`** — this maps a card
account to the travel `client.id` used everywhere else:

```sql
WHERE CAST(ca.attributes->>'travel_client_id' AS INTEGER) = {{ client_id }}
```

(`client_accounts.client_id` is the *card-product* client id — do not confuse it with
the travel client_id inside `attributes`.)

## Key tables

### client_accounts (`ca`)
`id`, `client_id`, `account_id`, `account_type` ('Credit'/…), `total_limit`,
`current_balance`, `currency_id`, `on_hold`, `attributes` (JSONB —
`travel_client_id`, etc.).
Central-card balance/limit queries (5116 side of cc_balance_join) read from here.

### client_cashback_detail (`ccd`)
`client_account_id` FK → `client_accounts.id`, `rules` (JSONB —
`default_client_cashback_percentage`), `cashback_balance_amount` (accumulated balance).

### cashback (`cb`)
One row per cashback event: `client_account_id`, `transaction_id`, `transaction_date`,
`amount` (**negative = reversal**), `percentage`, `vendor_account_id`.
Verified pattern (5383 IL Card Cashback): earned = `SUM(amount) FILTER (WHERE amount > 0)`,
reversed = `ABS(SUM(amount) FILTER (WHERE amount < 0))`.

### transactions
Card transactions: `card_id`, `transaction_date`, `amount`, `auth_amount`,
`posted_amount`/`posted_date`, `status`, `type`, `merchant_details`,
`cashback_processing_status`, `actual_currency`, `attributes`, `card_token`.
Cashback TDD rules (from KT): computed only for **completed** transactions, within a
12-day lookback, no cashback on international/foreign-currency transactions; CREDIT
events reduce cashback.

### Supporting tables
`cards`, `card_status`, `card_types`/`card_sub_types`, `card_providers`, `employees`
(cardholders), `vendor_accounts` (Corpay etc.), `merchant_details`, `billing_cycle`,
`client_deposits`, `statement_reports`, `cashback_redeem`,
`itilite_transactions_recon` (recon of card txns against ITILITE bookings), `currency`.

## Verified queries on this ds

- **5383** `il_card_cashback` — period cashback earned/reversed/net + rate + balance
  per travel client_id. Params: `client_id`, `start_date`, `end_date`
  (used as `>= start`, `< end` — end-exclusive!).
- 5116-style balance queries feed the cross-DB `results` joins
  (see [other-datasources.md](other-datasources.md)).

## Gotchas

1. End-exclusive date filtering in 5383 (`< end_date`) differs from the MySQL
   queries' BETWEEN — keep consistent within one analysis.
2. All amounts USD (US card program).
3. Join cashback via `client_account_id`, not travel client_id, then map at the end.
4. `itilite_transactions_recon` can have multiple rows for one transaction. Collapse
   to one row per `transaction_id` before counting reconciliation metrics.
5. Mastercard hotel-network rebates appear as Completed transactions whose
   `merchant_details` text contains `RBT` case-insensitively. Live data through
   2026-07-28 uses USD: credits have negative `posted_amount`, debit reversals have
   positive `posted_amount`, and net positive savings is `-SUM(posted_amount)`.
