SELECT a0."receipt_id" AS case_id, 'Received lot unloaded' AS activity, a0."unloaded_at" AS timestamp, 'receipt' AS source_table, a0."receipt_id" AS source_record_id, 'unloaded_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "receipt" WHERE (1=1)) a0  WHERE a0."unloaded_at" IS NOT NULL
UNION ALL
SELECT a0."receipt_id" AS case_id, 'Received quantity verified' AS activity, a0."counted_at" AS timestamp, 'receipt' AS source_table, a0."receipt_id" AS source_record_id, 'counted_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "receipt" WHERE (1=1)) a0  WHERE a0."counted_at" IS NOT NULL
UNION ALL
SELECT a0."receipt_id" AS case_id, 'Goods receipt posted' AS activity, a0."posted_at" AS timestamp, 'receipt' AS source_table, a0."receipt_id" AS source_record_id, 'posted_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "receipt" WHERE (1=1)) a0  WHERE a0."posted_at" IS NOT NULL
UNION ALL
SELECT a1."receipt_id" AS case_id, CASE WHEN a0."movement_type" = 311 THEN 'Received stock put away' END AS activity, a0."moved_at" AS timestamp, 'material_movement' AS source_table, a0."movement_id" AS source_record_id, 'moved_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "material_movement" WHERE (movement_type=311)) a0 JOIN "receipt" a1 ON a0."receipt_id"=a1."receipt_id" WHERE a0."moved_at" IS NOT NULL
ORDER BY case_id, timestamp, activity, source_table, source_record_id, source_timestamp_column;
