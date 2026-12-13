SELECT case_id, activity, timestamp FROM (
SELECT a0."job_id" AS case_id, 'passenger disembarkation start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."started_at" IS NOT NULL AND a0."job_code"='DP'
UNION ALL
SELECT a0."job_id" AS case_id, 'passenger disembarkation completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='DP'
UNION ALL
SELECT a0."job_id" AS case_id, 'baggage unloading start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."started_at" IS NOT NULL AND a0."job_code"='UL'
UNION ALL
SELECT a0."job_id" AS case_id, 'baggage unloading completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='UL'
UNION ALL
SELECT a0."job_id" AS case_id, 'cabin cleaning start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."started_at" IS NOT NULL AND a0."job_code"='CL'
UNION ALL
SELECT a0."job_id" AS case_id, 'cabin cleaning completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='CL'
UNION ALL
SELECT a0."job_id" AS case_id, 'refuelling start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."started_at" IS NOT NULL AND a0."job_code"='FU'
UNION ALL
SELECT a0."job_id" AS case_id, 'refuelling completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='FU'
UNION ALL
SELECT a0."job_id" AS case_id, 'catering loading start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."started_at" IS NOT NULL AND a0."job_code"='CA'
UNION ALL
SELECT a0."job_id" AS case_id, 'catering loading completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='CA'
UNION ALL
SELECT a0."job_id" AS case_id, 'baggage loading start' AS activity, a0."started_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'started_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."started_at" IS NOT NULL AND a0."job_code"='BL'
UNION ALL
SELECT a0."job_id" AS case_id, 'baggage loading completion' AS activity, a0."finished_at" AS timestamp, 'handling_jobs' AS source_table, json_array(a0."job_id") AS source_record_id, 'finished_at' AS source_timestamp_column, NULL AS occurrence_key FROM "handling_jobs" a0  WHERE a0."finished_at" IS NOT NULL AND a0."job_code"='BL'
);
