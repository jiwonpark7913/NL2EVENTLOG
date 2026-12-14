SELECT a0."plan_id" AS case_id, 'Production plan created' AS activity, a0."created_at" AS timestamp, 'production_plan' AS source_table, a0."plan_id" AS source_record_id, 'created_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "production_plan" WHERE (1=1)) a0  WHERE a0."created_at" IS NOT NULL
UNION ALL
SELECT a0."plan_id" AS case_id, 'Production plan released' AS activity, a0."released_at" AS timestamp, 'production_plan' AS source_table, a0."plan_id" AS source_record_id, 'released_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "production_plan" WHERE (1=1)) a0  WHERE a0."released_at" IS NOT NULL
UNION ALL
SELECT a1."plan_id" AS case_id, 'Production schedule revised' AS activity, a0."revised_at" AS timestamp, 'plan_revision' AS source_table, a0."plan_revision_id" AS source_record_id, 'revised_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "plan_revision" WHERE (1=1)) a0 JOIN "production_plan" a1 ON a0."plan_id"=a1."plan_id" WHERE a0."revised_at" IS NOT NULL
ORDER BY case_id, timestamp, activity, source_table, source_record_id, source_timestamp_column;
