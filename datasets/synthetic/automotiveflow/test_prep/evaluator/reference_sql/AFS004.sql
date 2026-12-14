SELECT case_id, activity, timestamp FROM (
SELECT CAST(a0.prod_id AS TEXT) AS case_id, 'Production order created' AS activity, a0.created_at AS timestamp, 'production_order/' || (CAST(a0.prod_id AS TEXT)) || '/prod_created' AS occurrence_id, 'production_order' AS source_table, (CAST(a0.prod_id AS TEXT)) AS source_key FROM production_order a0  WHERE a0.created_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a0.prod_id AS TEXT) AS case_id, 'Production order released' AS activity, a0.released_at AS timestamp, 'production_order/' || (CAST(a0.prod_id AS TEXT)) || '/prod_released' AS occurrence_id, 'production_order' AS source_table, (CAST(a0.prod_id AS TEXT)) AS source_key FROM production_order a0  WHERE a0.released_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a1.prod_id AS TEXT) AS case_id, 'Batch work instruction issued' AS activity, a0.instructed_at AS timestamp, 'production_operation/' || (CAST(a0.prod_id AS TEXT) || ':' || CAST(a0.operation_no AS TEXT)) || '/op_instructed' AS occurrence_id, 'production_operation' AS source_table, (CAST(a0.prod_id AS TEXT) || ':' || CAST(a0.operation_no AS TEXT)) AS source_key FROM production_operation a0 JOIN production_order a1 ON a0.prod_id=a1.prod_id WHERE a0.instructed_at IS NOT NULL AND (1=1)
) ORDER BY case_id,timestamp,activity,occurrence_id;
