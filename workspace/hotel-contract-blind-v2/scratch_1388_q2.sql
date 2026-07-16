WITH
contracted_properties AS (
    SELECT DISTINCT LOWER(TRIM(ba.name)) AS property_key
    FROM booking_data bd
    INNER JOIN booking_accomodation ba ON ba.booking_id = bd.booking_id
    WHERE bd.client_id = 1388
      AND bd.is_accomodation = 1
      AND NULLIF(TRIM(bd.client_contracted_code), '') IS NOT NULL
      AND UPPER(TRIM(bd.client_contracted_code)) NOT IN ('N/A', 'NA')
      AND NULLIF(TRIM(ba.name), '') IS NOT NULL
),
eligible_hotel_rows AS (
    SELECT fr.bookingId,
           LOWER(TRIM(td.city)) AS city_key,
           LOWER(TRIM(td.property)) AS property_key,
           TRIM(td.city) AS city_display,
           TRIM(td.property) AS property_display,
           COALESCE(td.totalNights, 0) AS room_nights,
           COALESCE(fr.total_transaction_amount, 0) AS spend
    FROM financials.lc_financial_report fr
    INNER JOIN financials.lc_travel_details td ON td.seqNumber = fr.seqNumber
    WHERE fr.companyId = 1388
      AND fr.status = '' AND fr.options != '-' AND fr.mis_options = 'Hotel'
      AND fr.transactionType = 'Booking' AND fr.tripId != '-'
      AND fr.dateOfTransaction >= '2026-04-01'
      AND fr.dateOfTransaction < '2026-07-01'
      AND NULLIF(TRIM(td.property), '') IS NOT NULL
      AND NULLIF(TRIM(td.city), '') IS NOT NULL
      AND NOT EXISTS (
          SELECT 1 FROM financials.lc_financial_report cancellation
          WHERE cancellation.companyId = fr.companyId
            AND cancellation.bookingId = fr.bookingId
            AND cancellation.transactionType = 'Cancellation'
      )
),
non_contracted AS (
    SELECT ehr.* FROM eligible_hotel_rows ehr
    LEFT JOIN contracted_properties cp ON cp.property_key = ehr.property_key
    WHERE cp.property_key IS NULL
),
property_summary AS (
    SELECT city_key, property_key, MIN(city_display) AS city,
           MIN(property_display) AS property, COUNT(DISTINCT bookingId) AS bookings,
           SUM(room_nights) AS nights, SUM(spend) AS spend
    FROM non_contracted
    GROUP BY city_key, property_key
    HAVING SUM(room_nights) >= 15
)
SELECT property AS "Recommended Property to Negotiate", city AS "City",
       bookings AS "Non-Contracted Bookings", nights AS "Total Non-Contracted Nights",
       ROUND(spend, 2) AS "Total Non-Contracted Spend (USD)",
       ROUND(spend * 0.05, 2) AS "Potential Savings (USD)"
FROM property_summary
ORDER BY spend DESC, nights DESC, city, property
LIMIT 100;
