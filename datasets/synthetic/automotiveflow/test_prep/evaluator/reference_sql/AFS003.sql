SELECT case_id, activity, timestamp FROM (
SELECT CAST(a0.plan_id AS TEXT) AS case_id, 'Production plan created' AS activity, a0.created_at AS timestamp, 'production_plan/' || (CAST(a0.plan_id AS TEXT)) || '/plan_created' AS occurrence_id, 'production_plan' AS source_table, (CAST(a0.plan_id AS TEXT)) AS source_key FROM production_plan a0  WHERE a0.created_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a0.plan_id AS TEXT) AS case_id, 'Production plan released' AS activity, a0.released_at AS timestamp, 'production_plan/' || (CAST(a0.plan_id AS TEXT)) || '/plan_released' AS occurrence_id, 'production_plan' AS source_table, (CAST(a0.plan_id AS TEXT)) AS source_key FROM production_plan a0  WHERE a0.released_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a1.plan_id AS TEXT) AS case_id, 'Production schedule revised' AS activity, a0.revised_at AS timestamp, 'plan_revision/' || (CAST(a0.plan_revision_id AS TEXT)) || '/plan_revised' AS occurrence_id, 'plan_revision' AS source_table, (CAST(a0.plan_revision_id AS TEXT)) AS source_key FROM plan_revision a0 JOIN production_plan a1 ON a0.plan_id=a1.plan_id WHERE a0.revised_at IS NOT NULL AND (1=1)
) ORDER BY case_id,timestamp,activity,occurrence_id;
