SELECT
    'period_rows' AS probe,
    TRIM(td.property) AS property_name,
    COUNT(*) AS row_count,
    COUNT(DISTINCT fr.bookingId) AS booking_count,
    SUM(td.totalNights) AS nights,
    ROUND(SUM(fr.total_transaction_amount), 2) AS spend,
    NULL AS contracted_code
FROM financials.lc_financial_report fr
JOIN financials.lc_travel_details td ON td.seqNumber = fr.seqNumber
WHERE fr.companyId = 1388
  AND fr.mis_options = 'Hotel'
  AND fr.transactionType = 'Booking'
  AND fr.tripId != '-'
  AND fr.dateOfTransaction >= '2026-04-01'
  AND fr.dateOfTransaction < '2026-07-01'
  AND LOWER(TRIM(td.property)) LIKE 'staybridge suites by holiday inn montgomery%'
  AND NOT EXISTS (
      SELECT 1 FROM financials.lc_financial_report cancellation
      WHERE cancellation.companyId = fr.companyId
        AND cancellation.bookingId = fr.bookingId
        AND cancellation.transactionType = 'Cancellation'
  )
GROUP BY TRIM(td.property)

UNION ALL

SELECT
    'historical_contract' AS probe,
    TRIM(ba.name) AS property_name,
    COUNT(*) AS row_count,
    COUNT(DISTINCT bd.booking_id) AS booking_count,
    NULL AS nights,
    NULL AS spend,
    GROUP_CONCAT(DISTINCT bd.client_contracted_code ORDER BY bd.client_contracted_code) AS contracted_code
FROM booking_data bd
JOIN booking_accomodation ba ON ba.booking_id = bd.booking_id
WHERE bd.client_id = 1388
  AND bd.is_accomodation = 1
  AND NULLIF(TRIM(bd.client_contracted_code), '') IS NOT NULL
  AND UPPER(TRIM(bd.client_contracted_code)) NOT IN ('N/A', 'NA')
  AND LOWER(TRIM(ba.name)) LIKE 'staybridge suites by holiday inn montgomery%'
GROUP BY TRIM(ba.name)
ORDER BY probe, property_name;
