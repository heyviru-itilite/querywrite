/*
Propel[US] - Hotel Contract Negotiation Opportunity (blind framework test)

Purpose:
  Find city/property combinations where a USD client booked at least 15 hotel room
  nights without a contracted rate and estimate opportunity at 5% of eligible spend.

Data source: 3 (Travel-Slave-DB, MySQL)
Parameters: {{ client_id }}, {{ start_date }}, {{ end_date }}
Grain: one row per normalized city + normalized property

Rules fixed by the request:
  - Booking transaction date defines the period; the full end date is included.
  - Booking rows only: reissues/reversals do not enter the base population.
  - Exclude a booking when any cancellation transaction exists for client+booking.
  - Exclude a property if this client has ever used a contracted code there.
  - Normalize matching keys with LOWER(TRIM(...)); retain readable display values.
  - Threshold is >= 15 room nights; estimated savings is 5% of spend.
*/
WITH
contracted_properties AS (
    SELECT DISTINCT
        LOWER(TRIM(ba.name)) AS property_key
    FROM booking_data bd
    INNER JOIN booking_accomodation ba
        ON ba.booking_id = bd.booking_id
    WHERE bd.client_id = {{ client_id }}
      AND bd.is_accomodation = 1
      AND NULLIF(TRIM(bd.client_contracted_code), '') IS NOT NULL
      AND UPPER(TRIM(bd.client_contracted_code)) NOT IN ('N/A', 'NA')
      AND NULLIF(TRIM(ba.name), '') IS NOT NULL
),
eligible_hotel_rows AS (
    SELECT
        fr.bookingId,
        LOWER(TRIM(td.city))                                      AS city_key,
        LOWER(TRIM(td.property))                                  AS property_key,
        TRIM(td.city)                                             AS city_display,
        TRIM(td.property)                                         AS property_display,
        COALESCE(td.totalNights, 0)                               AS room_nights,
        COALESCE(fr.total_transaction_amount, 0)                  AS spend
    FROM financials.lc_financial_report fr
    INNER JOIN financials.lc_travel_details td
        ON td.seqNumber = fr.seqNumber
    WHERE fr.companyId = {{ client_id }}
      AND fr.status = ''
      AND fr.options != '-'
      AND fr.mis_options = 'Hotel'
      AND fr.transactionType = 'Booking'
      AND fr.tripId != '-'
      AND fr.dateOfTransaction >= CAST(
            COALESCE(NULLIF('{{ start_date }}', ''),
                     DATE_FORMAT(DATE_SUB(CURDATE(), INTERVAL 6 MONTH), '%Y-%m-01'))
          AS DATE)
      AND fr.dateOfTransaction < DATE_ADD(
            CAST(COALESCE(NULLIF('{{ end_date }}', ''), CURDATE()) AS DATE),
            INTERVAL 1 DAY
          )
      AND NULLIF(TRIM(td.property), '') IS NOT NULL
      AND NULLIF(TRIM(td.city), '') IS NOT NULL
      AND NOT EXISTS (
          SELECT 1
          FROM financials.lc_financial_report cancellation
          WHERE cancellation.companyId = fr.companyId
            AND cancellation.bookingId = fr.bookingId
            AND cancellation.transactionType = 'Cancellation'
      )
),
non_contracted AS (
    SELECT ehr.*
    FROM eligible_hotel_rows ehr
    LEFT JOIN contracted_properties cp
        ON cp.property_key = ehr.property_key
    WHERE cp.property_key IS NULL
),
property_summary AS (
    SELECT
        city_key,
        property_key,
        MIN(city_display)                                         AS city,
        MIN(property_display)                                     AS property,
        COUNT(DISTINCT bookingId)                                 AS bookings,
        SUM(room_nights)                                          AS nights,
        SUM(spend)                                                AS spend
    FROM non_contracted
    GROUP BY city_key, property_key
    HAVING SUM(room_nights) >= 15
       AND SUM(spend) > 0
)
SELECT
    property                                                      AS "Recommended Property to Negotiate",
    city                                                          AS "City",
    bookings                                                      AS "Non-Contracted Bookings",
    nights                                                        AS "Total Non-Contracted Nights",
    ROUND(spend, 2)                                               AS "Total Non-Contracted Spend (USD)",
    ROUND(spend * 0.05, 2)                                        AS "Potential Savings (USD)"
FROM property_summary
ORDER BY spend DESC, nights DESC, city, property
LIMIT 100;
