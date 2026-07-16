/*
Propel[US] - Weekly Modification SBT Trend

Purpose:
  Weekly modification/reschedule SBT at leg grain for Flight, Hotel, Car, and Overall.

Data source: 4 (Travel-Slave-DB-2, MySQL)
Parameters: {{ client_id }}, {{ start_date }}, {{ end_date }}
Date basis: transaction_data.date_of_trans; full end date included.
Week: Monday through Sunday, labeled by Monday week_start.
*/
WITH modification_legs AS (
    SELECT
        DATE_SUB(DATE(td.date_of_trans), INTERVAL WEEKDAY(td.date_of_trans) DAY) AS week_start,
        CASE td.type_of_transaction
            WHEN 'Flight Booking' THEN 'Flight'
            WHEN 'Hotel Booking'  THEN 'Hotel'
            WHEN 'Car Booking'    THEN 'Car'
        END AS travel_vertical,
        bd.id AS booking_leg_id,
        CASE
            WHEN bd.created_by = staff.username
              OR bd.created_by = 'bookingqueue@itilite.com'
              OR LOWER(td.remarks) = 'automated cancel staff'
            THEN 1 ELSE 0
        END AS is_self_service
    FROM booking_data bd
    INNER JOIN transaction_data td
        ON td.id = bd.id
    INNER JOIN client c
        ON c.id = bd.client_id
    LEFT JOIN trip t
        ON t.trip_id = bd.trip_id
    LEFT JOIN staff
        ON staff.id = t.staff_id
    WHERE bd.client_id = {{ client_id }}
      AND c.currency = 'USD'
      AND bd.is_reschedule = 1
      AND td.onetime_mis = 0
      AND (
            (td.verified = 1 AND td.remarks IN (
                'automated booking',
                'ticket auto fetch',
                'automated cancel',
                'automated cancel staff',
                'automated trip fees service charge',
                'manual trip fees service charge',
                'automated leg fees service charge',
                'automated reschedule'
            ))
            OR td.verified = 2
          )
      AND td.type_of_transaction IN ('Flight Booking', 'Hotel Booking', 'Car Booking')
      AND td.date_of_trans >= CAST('{{ start_date }}' AS DATE)
      AND td.date_of_trans < DATE_ADD(CAST('{{ end_date }}' AS DATE), INTERVAL 1 DAY)
      AND COALESCE(bd.reason_offline_book, '') NOT IN (
          'Reschedule / New booking',
          'Reschedule',
          'Extension',
          'Client contracted hotel, booked over email',
          'VISA purpose hence booked offline'
      )
),
weekly_vertical AS (
    SELECT
        week_start,
        travel_vertical,
        COUNT(DISTINCT booking_leg_id) AS modified_legs,
        COUNT(DISTINCT CASE WHEN is_self_service = 1 THEN booking_leg_id END)
            AS self_service_modified_legs
    FROM modification_legs
    GROUP BY week_start, travel_vertical
),
weekly_overall AS (
    SELECT
        week_start,
        'Overall' AS travel_vertical,
        COUNT(DISTINCT booking_leg_id) AS modified_legs,
        COUNT(DISTINCT CASE WHEN is_self_service = 1 THEN booking_leg_id END)
            AS self_service_modified_legs
    FROM modification_legs
    GROUP BY week_start
),
combined AS (
    SELECT * FROM weekly_vertical
    UNION ALL
    SELECT * FROM weekly_overall
)
SELECT
    DATE_FORMAT(week_start, '%Y-%m-%d') AS "Week Start",
    travel_vertical AS "Travel Vertical",
    modified_legs AS "Modified Legs",
    self_service_modified_legs AS "Self-Service Modified Legs",
    ROUND(self_service_modified_legs * 100.0 / NULLIF(modified_legs, 0), 2)
        AS "Modification SBT (%)"
FROM combined
ORDER BY week_start,
         FIELD(travel_vertical, 'Overall', 'Flight', 'Hotel', 'Car');
