SELECT case_id, activity, timestamp FROM (
SELECT a0."turn_id" AS case_id, 'ground-handling coordination start' AS activity, a0."handling_started_at" AS timestamp, 'turnarounds' AS source_table, json_array(a0."turn_id") AS source_record_id, 'handling_started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "turnarounds" a0  WHERE a0."handling_started_at" IS NOT NULL
UNION ALL
SELECT a1."turn_id" AS case_id, 'cabin cleaning start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0 JOIN "turnarounds" a1 ON a0."turn_id"=a1."turn_id" WHERE a0."started_at" IS NOT NULL AND a0."job_code"='CL'
UNION ALL
SELECT a1."turn_id" AS case_id, 'cabin cleaning completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0 JOIN "turnarounds" a1 ON a0."turn_id"=a1."turn_id" WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='CL'
UNION ALL
SELECT a1."turn_id" AS case_id, 'refuelling start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0 JOIN "turnarounds" a1 ON a0."turn_id"=a1."turn_id" WHERE a0."started_at" IS NOT NULL AND a0."job_code"='FU'
UNION ALL
SELECT a1."turn_id" AS case_id, 'refuelling completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0 JOIN "turnarounds" a1 ON a0."turn_id"=a1."turn_id" WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='FU'
);
