SELECT case_id, activity, timestamp FROM (
SELECT a2."flight_id" AS case_id, 'cabin cleaning start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0 JOIN "turnarounds" a1 ON a0."turn_id"=a1."turn_id" JOIN "flights" a2 ON a1."outbound_id"=a2."flight_id" WHERE a0."started_at" IS NOT NULL AND a0."job_code"='CL'
UNION ALL
SELECT a2."flight_id" AS case_id, 'cabin cleaning completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0 JOIN "turnarounds" a1 ON a0."turn_id"=a1."turn_id" JOIN "flights" a2 ON a1."outbound_id"=a2."flight_id" WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='CL'
UNION ALL
SELECT a1."flight_id" AS case_id, 'gate boarding session start' AS activity, a0."started_at" AS timestamp, 'boarding_sessions' AS source_table, json_array(a0."session_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "boarding_sessions" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" WHERE a0."started_at" IS NOT NULL
);
