SELECT case_id, activity, timestamp FROM (
SELECT a0."booking_id" AS case_id, 'reservation creation' AS activity, a0."booked_at" AS timestamp, 'bookings' AS source_table, json_array(a0."booking_id") AS source_record_id, 'booked_at' AS source_timestamp_column, NULL AS occurrence_key FROM "bookings" a0  WHERE a0."booked_at" IS NOT NULL
UNION ALL
SELECT a3."booking_id" AS case_id, 'rejected boarding scan' AS activity, a0."action_at" AS timestamp, 'passenger_actions' AS source_table, json_array(a0."action_id") AS source_record_id, 'action_at' AS source_timestamp_column, NULL AS occurrence_key FROM "passenger_actions" a0 JOIN "passenger_legs" a1 ON a0."leg_id"=a1."leg_id" JOIN "tickets" a2 ON a1."ticket_id"=a2."ticket_id" JOIN "bookings" a3 ON a2."booking_id"=a3."booking_id" WHERE a0."action_at" IS NOT NULL AND a0."action_code"='RJ'
);
