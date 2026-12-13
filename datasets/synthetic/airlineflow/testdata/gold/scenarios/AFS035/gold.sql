SELECT case_id, activity, timestamp FROM (
SELECT a1."visit_id" AS case_id, 'security queue entry' AS activity, a0."observed_at" AS timestamp, 'security_events' AS source_table, json_array(a0."event_id") AS source_record_id, 'observed_at' AS source_timestamp_column, NULL AS occurrence_key FROM "security_events" a0 JOIN "security_visits" a1 ON a0."visit_id"=a1."visit_id" WHERE a0."observed_at" IS NOT NULL AND a0."point"='Q'
UNION ALL
SELECT a1."visit_id" AS case_id, 'security screening start' AS activity, a0."observed_at" AS timestamp, 'security_events' AS source_table, json_array(a0."event_id") AS source_record_id, 'observed_at' AS source_timestamp_column, NULL AS occurrence_key FROM "security_events" a0 JOIN "security_visits" a1 ON a0."visit_id"=a1."visit_id" WHERE a0."observed_at" IS NOT NULL AND a0."point"='S'
);
