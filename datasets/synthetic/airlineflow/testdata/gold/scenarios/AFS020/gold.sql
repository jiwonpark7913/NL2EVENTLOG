SELECT case_id, activity, timestamp FROM (
SELECT a1."flight_id" AS case_id, 'actual off-block' AS activity, a0."value_at" AS timestamp, 'movement_reports' AS source_table, json_array(a0."report_id") AS source_record_id, 'value_at' AS source_timestamp_column, NULL AS occurrence_key FROM "movement_reports" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" WHERE a0."value_at" IS NOT NULL AND a0."kind"='OUT'
UNION ALL
SELECT a1."flight_id" AS case_id, 'actual take-off' AS activity, a0."value_at" AS timestamp, 'movement_reports' AS source_table, json_array(a0."report_id") AS source_record_id, 'value_at' AS source_timestamp_column, NULL AS occurrence_key FROM "movement_reports" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" WHERE a0."value_at" IS NOT NULL AND a0."kind"='AIR'
UNION ALL
SELECT a1."flight_id" AS case_id, 'actual landing' AS activity, a0."value_at" AS timestamp, 'movement_reports' AS source_table, json_array(a0."report_id") AS source_record_id, 'value_at' AS source_timestamp_column, NULL AS occurrence_key FROM "movement_reports" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" WHERE a0."value_at" IS NOT NULL AND a0."kind"='LAND'
UNION ALL
SELECT a1."flight_id" AS case_id, 'actual in-block' AS activity, a0."value_at" AS timestamp, 'movement_reports' AS source_table, json_array(a0."report_id") AS source_record_id, 'value_at' AS source_timestamp_column, NULL AS occurrence_key FROM "movement_reports" a0 JOIN "flights" a1 ON a0."flight_id"=a1."flight_id" WHERE a0."value_at" IS NOT NULL AND a0."kind"='IN'
);
