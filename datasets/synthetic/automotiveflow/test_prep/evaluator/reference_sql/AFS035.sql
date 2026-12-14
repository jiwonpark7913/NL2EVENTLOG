SELECT case_id, activity, timestamp FROM (
SELECT CAST(a0.receipt_id AS TEXT) AS case_id, 'Received lot unloaded' AS activity, a0.unloaded_at AS timestamp, 'receipt/' || (CAST(a0.receipt_id AS TEXT)) || '/receipt_unloaded' AS occurrence_id, 'receipt' AS source_table, (CAST(a0.receipt_id AS TEXT)) AS source_key FROM receipt a0  WHERE a0.unloaded_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a0.receipt_id AS TEXT) AS case_id, 'Received quantity verified' AS activity, a0.counted_at AS timestamp, 'receipt/' || (CAST(a0.receipt_id AS TEXT)) || '/receipt_counted' AS occurrence_id, 'receipt' AS source_table, (CAST(a0.receipt_id AS TEXT)) AS source_key FROM receipt a0  WHERE a0.counted_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a0.receipt_id AS TEXT) AS case_id, 'Goods receipt posted' AS activity, a0.posted_at AS timestamp, 'receipt/' || (CAST(a0.receipt_id AS TEXT)) || '/receipt_posted' AS occurrence_id, 'receipt' AS source_table, (CAST(a0.receipt_id AS TEXT)) AS source_key FROM receipt a0  WHERE a0.posted_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a1.receipt_id AS TEXT) AS case_id, 'Received stock put away' AS activity, a0.moved_at AS timestamp, 'material_movement/' || (CAST(a0.movement_id AS TEXT)) || '/movement_putaway' AS occurrence_id, 'material_movement' AS source_table, (CAST(a0.movement_id AS TEXT)) AS source_key FROM material_movement a0 JOIN receipt a1 ON a0.receipt_id=a1.receipt_id WHERE a0.moved_at IS NOT NULL AND (a0.movement_type=311)
UNION ALL
SELECT CAST(a1.receipt_id AS TEXT) AS case_id, 'Material staged at line' AS activity, a0.moved_at AS timestamp, 'material_movement/' || (CAST(a0.movement_id AS TEXT)) || '/movement_stage' AS occurrence_id, 'material_movement' AS source_table, (CAST(a0.movement_id AS TEXT)) AS source_key FROM material_movement a0 JOIN receipt a1 ON a0.receipt_id=a1.receipt_id WHERE a0.moved_at IS NOT NULL AND (a0.movement_type=901)
UNION ALL
SELECT CAST(a1.receipt_id AS TEXT) AS case_id, 'Material issued to production' AS activity, a0.moved_at AS timestamp, 'material_movement/' || (CAST(a0.movement_id AS TEXT)) || '/movement_issue' AS occurrence_id, 'material_movement' AS source_table, (CAST(a0.movement_id AS TEXT)) AS source_key FROM material_movement a0 JOIN receipt a1 ON a0.receipt_id=a1.receipt_id WHERE a0.moved_at IS NOT NULL AND (a0.movement_type=261)
UNION ALL
SELECT CAST(a1.receipt_id AS TEXT) AS case_id, 'Material returned from production' AS activity, a0.moved_at AS timestamp, 'material_movement/' || (CAST(a0.movement_id AS TEXT)) || '/movement_return' AS occurrence_id, 'material_movement' AS source_table, (CAST(a0.movement_id AS TEXT)) AS source_key FROM material_movement a0 JOIN receipt a1 ON a0.receipt_id=a1.receipt_id WHERE a0.moved_at IS NOT NULL AND (a0.movement_type=262)
) ORDER BY case_id,timestamp,activity,occurrence_id;
