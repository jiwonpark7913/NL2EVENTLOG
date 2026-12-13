SELECT case_id, activity, timestamp FROM (
SELECT a2."flight_id" AS case_id, 'rejected boarding scan' AS activity, a0."action_at" AS timestamp, 'passenger_actions' AS source_table, json_array(a0."action_id") AS source_record_id, 'action_at' AS source_timestamp_column, NULL AS occurrence_key FROM "passenger_actions" a0 JOIN "passenger_legs" a1 ON a0."leg_id"=a1."leg_id" JOIN "flights" a2 ON a1."flight_id"=a2."flight_id" WHERE a0."action_at" IS NOT NULL AND a0."action_code"='RJ'
UNION ALL
SELECT a1."flight_id" AS case_id, 'gate boarding session start' AS activity, a0."started_at" AS timestamp, 'boarding_sessions' AS source_table, json_array(a0."session_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "boarding_sessions" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" WHERE a0."started_at" IS NOT NULL
UNION ALL
SELECT a1."flight_id" AS case_id, 'gate boarding session close' AS activity, a0."closed_at" AS timestamp, 'boarding_sessions' AS source_table, json_array(a0."session_id") AS source_record_id, 'closed_at' AS source_timestamp_column, NULL AS occurrence_key FROM "boarding_sessions" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" WHERE a0."closed_at" IS NOT NULL
);
