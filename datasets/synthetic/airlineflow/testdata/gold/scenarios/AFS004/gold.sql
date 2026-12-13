SELECT case_id, activity, timestamp FROM (
SELECT a0."turn_id" AS case_id, 'aircraft readiness' AS activity, a0."ready_at" AS timestamp, 'turnarounds' AS source_table, json_array(a0."turn_id") AS source_record_id, 'ready_at' AS source_timestamp_column, NULL AS occurrence_key FROM "turnarounds" a0  WHERE a0."ready_at" IS NOT NULL
UNION ALL
SELECT a2."turn_id" AS case_id, 'gate boarding session start' AS activity, a0."started_at" AS timestamp, 'boarding_sessions' AS source_table, json_array(a0."session_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "boarding_sessions" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" JOIN "turnarounds" a2 ON a1."flight_id"=a2."outbound_id" WHERE a0."started_at" IS NOT NULL
UNION ALL
SELECT a2."turn_id" AS case_id, 'gate boarding session close' AS activity, a0."closed_at" AS timestamp, 'boarding_sessions' AS source_table, json_array(a0."session_id") AS source_record_id, 'closed_at' AS source_timestamp_column, NULL AS occurrence_key FROM "boarding_sessions" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" JOIN "turnarounds" a2 ON a1."flight_id"=a2."outbound_id" WHERE a0."closed_at" IS NOT NULL
UNION ALL
SELECT a2."turn_id" AS case_id, 'actual off-block' AS activity, a0."value_at" AS timestamp, 'movement_reports' AS source_table, json_array(a0."report_id") AS source_record_id, 'value_at' AS source_timestamp_column, NULL AS occurrence_key FROM "movement_reports" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" JOIN "turnarounds" a2 ON a1."flight_id"=a2."outbound_id" WHERE a0."value_at" IS NOT NULL AND a0."kind"='OUT'
);
