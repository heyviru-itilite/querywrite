SELECT
  t.trip_id AS `Trip ID`,
  t.client_id AS `Client ID`,
  c.company_name AS `Client Name`,
  t.staff_id AS `Traveler Staff ID`,
  s.name AS `Traveler Name`,
  s.email AS `Traveler Email`,
  t.journey_from_date AS `Journey Start Date`,
  t.journey_to_date AS `Journey End Date`,
  t.travel_city_from AS `Origin City`,
  t.travel_city_to AS `Destination City`,
  t.trip_actual_total AS `Trip Actual Total`,
  t.last_updated AS `Cancelled/Updated At`,
  'Cancelled' AS `Trip Status`
FROM trip t
LEFT JOIN client c ON c.id = t.client_id
LEFT JOIN staff s ON s.id = t.staff_id
WHERE t.trip_status = 4
  AND DATE(t.last_updated) = CURDATE()
ORDER BY t.last_updated DESC, t.trip_id;
