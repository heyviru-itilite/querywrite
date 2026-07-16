# User-API-Prod / USM (Redash ds=30) — MySQL

User & company management (USM). 109 tables. Full dump: `_raw/ds_30_schema.json`.
This is where **company identity** lives — the travel DB's `client.id` is a
*product-side* id, not the USM company id.

## THE mapping query (travel client_id ↔ USM company id)

```sql
SELECT pcm.client_id AS travel_client_id,
       c.id          AS usm_id,
       c.name,
       pcm.currency,
       CASE pcm.product_id WHEN 1 THEN 'Travel'
                           WHEN 2 THEN 'Expense'
                           WHEN 3 THEN 'Card' END AS product
FROM product_company_mapping pcm
LEFT JOIN account_company c ON c.id = pcm.company_id
WHERE pcm.is_active = 1
```

- `product_company_mapping.client_id` = the id inside each product DB
  (for `product_id = 1` it equals travel `client.id`).
- One USM company can map to multiple products (travel + expense + card).

## Key tables

### account_company
`id` (USM id), `name`, `is_active`, **`is_test`**, **`is_churned`**, `city`, `state`,
`country`, `extra_fields`, `two_fa_enabled`.
→ Exclude `is_test = 1` and `is_churned = 1` in all-client analyses.

### product_company_mapping
`company_id` → `account_company.id`, `client_id` (product-side), `product_id`
(1=Travel, 2=Expense, 3=Card), `currency`, `is_active`, `is_default`, **`is_demo`**.

### account_user
`id`, `company_id`, `email`, `first_name`/`last_name`, `is_active`, `role`,
`last_login`, `date_joined`, `is_central_booker`.
User-level joins to travel `staff` are by **email** (no shared numeric id).

### Org structure & profile
`entity`, `department`, `business_unit`, `employee_level`, `employee_info`,
`user_travel_info` (travel prefs), `user_personal_info`, `custom_attribute(_value)`,
`approvers`, `approver_user_mapping`, `approval_company_mapping`,
`delegation_mapping`, `membership_details` + `loyalty_programs` (airline/hotel
loyalty), `company_configs` / `default_company_configs`, `company_sso_mapping`.

### Embedded events schema
`itilite_events.*` (events product: `events`, `event_trips_mapping`,
`event_participants`, …) is visible through this data source too.

## Gotchas

1. Don't sum anything financial here — USM has no money tables.
2. `request_response*` tables are API logs with dated auto-partitions — ignore.
3. When a "client list" is needed for all-client scans, this + travel `client.demo`
   is the canonical exclusion set (test/churned/demo).
