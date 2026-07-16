/*
Propel[US] - Monthly Hotel Spend Trend (SMOKE TEST)

PURPOSE: One row per calendar month for a single client: month (YYYY-MM),
  hotel bookings count, total hotel spend (client currency), avg rate per night.
  Built as a pipeline smoke test; overlaps with verified 5137 (Total Hotel Spend),
  which remains the production query.

DATA SOURCE: ds=4 Travel-Slave-DB-2 -> financial_dashboard.dashboard_avg_hotel_cost
  Same source as verified baseline 5137: one row per hotel booking, Django-maintained,
  matches the insights website (lc_financial_report row-level sums run ~0.02% lower;
  see diagnostics.md). Amounts are in the client's native currency (USD for LC clients).

PARAMS:
  {{ client_id }}  (required)  travel client id
  {{ start_date }} (optional)  YYYY-MM-DD, default = first day of month 6 months ago
  {{ end_date }}   (optional)  YYYY-MM-DD, default = today

LOGIC DECISIONS:
  - Month spine (recursive CTE) so every month in the range appears, zero-filled --
    empty periods return rows of zeros, not an error.
  - date_of_transaction is DATETIME: the end bound is applied as
    `< end_date + 1 day` so bookings ON the end date are included. NOTE: baseline
    5137 uses inclusive BETWEEN, which silently drops end-date rows with a
    time-of-day > 00:00:00 -- expect a positive delta vs 5137 when the client has
    bookings on the end date (quantified in diagnostics.md).
  - avg_rate_per_night = SUM(total_amount) / SUM(no_of_nights) per month
    (same methodology as 5137's per-month "Avg Price per Night").
  - COUNT(*) on dashboard_avg_hotel_cost = hotel bookings (1 row per booking;
    verified vs lc_financial_report row counts, delta <= 1 row/month from $0 lines).

CAVEATS:
  - A few $0 bookings exist (4 for client 1388 in H1-2026); they are counted as
    bookings, matching 5137/insights methodology.
  - USD ("LC") clients only by convention (Propel[US]); table itself is currency-agnostic
    (amounts in client native currency).
*/
WITH RECURSIVE
months AS (
    SELECT CAST(DATE_FORMAT(COALESCE(NULLIF('{{ start_date }}', ''), DATE_SUB(CURDATE(), INTERVAL 6 MONTH)), '%Y-%m-01') AS DATE) AS month_start
    UNION ALL
    SELECT DATE_ADD(m.month_start, INTERVAL 1 MONTH)
    FROM months m
    WHERE m.month_start < CAST(DATE_FORMAT(CAST(COALESCE(NULLIF('{{ end_date }}', ''), CURDATE()) AS DATE), '%Y-%m-01') AS DATE)
),
hotel_monthly AS (
    SELECT
        CAST(DATE_FORMAT(h.date_of_transaction, '%Y-%m-01') AS DATE) AS month_start,
        COUNT(*)             AS hotel_bookings,
        SUM(h.no_of_nights)  AS room_nights,
        SUM(h.total_amount)  AS total_spend
    FROM financial_dashboard.dashboard_avg_hotel_cost h
    WHERE h.client_id = {{ client_id }}
      AND h.date_of_transaction >= CAST(COALESCE(NULLIF('{{ start_date }}', ''), DATE_FORMAT(DATE_SUB(CURDATE(), INTERVAL 6 MONTH), '%Y-%m-01')) AS DATE)
      AND h.date_of_transaction <  DATE_ADD(CAST(COALESCE(NULLIF('{{ end_date }}', ''), CURDATE()) AS DATE), INTERVAL 1 DAY)
    GROUP BY 1
)
SELECT
    DATE_FORMAT(m.month_start, '%Y-%m')                                 AS month,
    COALESCE(hm.hotel_bookings, 0)                                      AS hotel_bookings,
    ROUND(COALESCE(hm.total_spend, 0), 2)                               AS total_hotel_spend,
    ROUND(COALESCE(hm.total_spend / NULLIF(hm.room_nights, 0), 0), 2)   AS avg_rate_per_night
FROM months m
LEFT JOIN hotel_monthly hm ON hm.month_start = m.month_start
ORDER BY m.month_start;
