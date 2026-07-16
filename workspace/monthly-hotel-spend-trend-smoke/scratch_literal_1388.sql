-- Scratch: draft logic with literals (client 1388, 2026-01-01..2026-06-30)
WITH RECURSIVE
months AS (
    SELECT CAST(DATE_FORMAT(COALESCE(NULLIF('2026-01-01', ''), DATE_SUB(CURDATE(), INTERVAL 6 MONTH)), '%Y-%m-01') AS DATE) AS month_start
    UNION ALL
    SELECT DATE_ADD(m.month_start, INTERVAL 1 MONTH)
    FROM months m
    WHERE m.month_start < CAST(DATE_FORMAT(CAST(COALESCE(NULLIF('2026-06-30', ''), CURDATE()) AS DATE), '%Y-%m-01') AS DATE)
),
hotel_monthly AS (
    SELECT
        CAST(DATE_FORMAT(h.date_of_transaction, '%Y-%m-01') AS DATE) AS month_start,
        COUNT(*)             AS hotel_bookings,
        SUM(h.no_of_nights)  AS room_nights,
        SUM(h.total_amount)  AS total_spend
    FROM financial_dashboard.dashboard_avg_hotel_cost h
    WHERE h.client_id = 1388
      AND h.date_of_transaction >= CAST(COALESCE(NULLIF('2026-01-01', ''), DATE_FORMAT(DATE_SUB(CURDATE(), INTERVAL 6 MONTH), '%Y-%m-01')) AS DATE)
      AND h.date_of_transaction <  DATE_ADD(CAST(COALESCE(NULLIF('2026-06-30', ''), CURDATE()) AS DATE), INTERVAL 1 DAY)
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
