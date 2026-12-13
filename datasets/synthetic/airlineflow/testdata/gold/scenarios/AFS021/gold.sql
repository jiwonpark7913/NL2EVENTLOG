SELECT case_id, activity, timestamp FROM (
SELECT a1."flight_id" AS case_id, 'gate boarding session start' AS activity, a0."started_at" AS timestamp, 'boarding_sessions' AS source_table, json_array(a0."session_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "boarding_sessions" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" WHERE a0."started_at" IS NOT NULL
UNION ALL
SELECT a1."flight_id" AS case_id, 'gate boarding session close' AS activity, a0."closed_at" AS timestamp, 'boarding_sessions' AS source_table, json_array(a0."session_id") AS source_record_id, 'closed_at' AS source_timestamp_column, NULL AS occurrence_key FROM "boarding_sessions" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" WHERE a0."closed_at" IS NOT NULL
UNION ALL
SELECT a1."flight_id" AS case_id, 'actual off-block' AS activity, a0."value_at" AS timestamp, 'movement_reports' AS source_table, json_array(a0."report_id") AS source_record_id, 'value_at' AS source_timestamp_column, NULL AS occurrence_key FROM "movement_reports" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" WHERE a0."value_at" IS NOT NULL AND a0."kind"='OUT'
);
