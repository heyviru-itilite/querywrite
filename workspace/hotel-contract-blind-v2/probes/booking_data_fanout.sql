WITH base AS (
    SELECT fr.seqNumber, fr.bookingId, td.totalNights, fr.total_transaction_amount
    FROM financials.lc_financial_report fr
    JOIN financials.lc_travel_details td ON td.seqNumber = fr.seqNumber
    WHERE fr.companyId = 1388
      AND fr.mis_options = 'Hotel'
      AND fr.transactionType = 'Booking'
      AND fr.tripId != '-'
      AND fr.dateOfTransaction >= '2026-04-01'
      AND fr.dateOfTransaction < '2026-07-01'
      AND LOWER(TRIM(td.property)) = 'staybridge suites by holiday inn montgomery -'
      AND NOT EXISTS (
          SELECT 1 FROM financials.lc_financial_report cancellation
          WHERE cancellation.companyId = fr.companyId
            AND cancellation.bookingId = fr.bookingId
            AND cancellation.transactionType = 'Cancellation'
      )
)
SELECT
    b.bookingId,
    COUNT(DISTINCT b.seqNumber) AS base_financial_rows,
    COUNT(*) AS rows_after_booking_data_join,
    COUNT(DISTINCT bd.id) AS matched_booking_data_rows,
    MAX(b.totalNights) AS true_nights,
    SUM(b.totalNights) AS nights_after_join,
    MAX(b.total_transaction_amount) AS true_spend,
    ROUND(SUM(b.total_transaction_amount), 2) AS spend_after_join
FROM base b
LEFT JOIN booking_data bd
  ON bd.booking_id = b.bookingId
 AND bd.client_id = 1388
GROUP BY b.bookingId;
