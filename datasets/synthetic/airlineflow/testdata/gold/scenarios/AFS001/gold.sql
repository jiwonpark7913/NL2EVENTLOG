SELECT case_id, activity, timestamp FROM (
SELECT a2."turn_id" AS case_id, 'actual landing' AS activity, a0."value_at" AS timestamp, 'movement_reports' AS source_table, json_array(a0."report_id") AS source_record_id, 'value_at' AS source_timestamp_column, NULL AS occurrence_key FROM "movement_reports" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" JOIN "turnarounds" a2 ON a1."flight_id"=a2."inbound_id" WHERE a0."value_at" IS NOT NULL AND a0."kind"='LAND'
UNION ALL
SELECT a2."turn_id" AS case_id, 'actual in-block' AS activity, a0."value_at" AS timestamp, 'movement_reports' AS source_table, json_array(a0."report_id") AS source_record_id, 'value_at' AS source_timestamp_column, NULL AS occurrence_key FROM "movement_reports" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" JOIN "turnarounds" a2 ON a1."flight_id"=a2."inbound_id" WHERE a0."value_at" IS NOT NULL AND a0."kind"='IN'
UNION ALL
SELECT a1."turn_id" AS case_id, 'passenger disembarkation start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0 JOIN "turnarounds" a1 ON a0."turn_id"=a1."turn_id" WHERE a0."started_at" IS NOT NULL AND a0."job_code"='DP'
UNION ALL
SELECT a1."turn_id" AS case_id, 'passenger disembarkation completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0 JOIN "turnarounds" a1 ON a0."turn_id"=a1."turn_id" WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='DP'
UNION ALL
SELECT a1."turn_id" AS case_id, 'baggage unloading start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0 JOIN "turnarounds" a1 ON a0."turn_id"=a1."turn_id" WHERE a0."started_at" IS NOT NULL AND a0."job_code"='UL'
UNION ALL
SELECT a1."turn_id" AS case_id, 'baggage unloading completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0 JOIN "turnarounds" a1 ON a0."turn_id"=a1."turn_id" WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='UL'
);
