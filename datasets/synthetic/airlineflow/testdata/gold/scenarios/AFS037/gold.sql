SELECT case_id, activity, timestamp FROM (
SELECT a2."leg_id" AS case_id, 'security screening completion' AS activity, a0."observed_at" AS timestamp, 'security_events' AS source_table, json_array(a0."event_id") AS source_record_id, 'observed_at' AS source_timestamp_column, NULL AS occurrence_key FROM "security_events" a0 JOIN "security_visits" a1 ON a0."visit_id"=a1."visit_id" JOIN "passenger_legs" a2 ON a1."leg_id"=a2."leg_id" WHERE a0."observed_at" IS NOT NULL AND a0."point"='C'
UNION ALL
SELECT a1."leg_id" AS case_id, 'confirmed passenger boarding' AS activity, a0."action_at" AS timestamp, 'passenger_actions' AS source_table, json_array(a0."action_id") AS source_record_id, 'action_at' AS source_timestamp_column, NULL AS occurrence_key FROM "passenger_actions" a0 JOIN "passenger_legs" a1 ON a0."leg_id"=a1."leg_id" WHERE a0."action_at" IS NOT NULL AND a0."action_code"='BD'
);
