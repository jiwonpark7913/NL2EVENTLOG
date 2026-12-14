SELECT case_id, activity, timestamp FROM (
SELECT CAST(a1.revision_id AS TEXT) AS case_id, 'Engineering change approved' AS activity, a0.approved_at AS timestamp, 'engineering_change/' || (CAST(a0.change_id AS TEXT)) || '/change_approved' AS occurrence_id, 'engineering_change' AS source_table, (CAST(a0.change_id AS TEXT)) AS source_key FROM engineering_change a0 JOIN bom_revision a1 ON a0.change_id=a1.change_id WHERE a0.approved_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a0.revision_id AS TEXT) AS case_id, 'BOM revision created' AS activity, a0.created_at AS timestamp, 'bom_revision/' || (CAST(a0.revision_id AS TEXT)) || '/bom_created' AS occurrence_id, 'bom_revision' AS source_table, (CAST(a0.revision_id AS TEXT)) AS source_key FROM bom_revision a0  WHERE a0.created_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a0.revision_id AS TEXT) AS case_id, 'BOM revision released' AS activity, a0.released_at AS timestamp, 'bom_revision/' || (CAST(a0.revision_id AS TEXT)) || '/bom_released' AS occurrence_id, 'bom_revision' AS source_table, (CAST(a0.revision_id AS TEXT)) AS source_key FROM bom_revision a0  WHERE a0.released_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a1.revision_id AS TEXT) AS case_id, 'Engineering change implemented' AS activity, a0.implemented_at AS timestamp, 'engineering_change/' || (CAST(a0.change_id AS TEXT)) || '/change_implemented' AS occurrence_id, 'engineering_change' AS source_table, (CAST(a0.change_id AS TEXT)) AS source_key FROM engineering_change a0 JOIN bom_revision a1 ON a0.change_id=a1.change_id WHERE a0.implemented_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a1.revision_id AS TEXT) AS case_id, 'Batch production started' AS activity, a0.actual_start_at AS timestamp, 'production_order/' || (CAST(a0.prod_id AS TEXT)) || '/prod_started' AS occurrence_id, 'production_order' AS source_table, (CAST(a0.prod_id AS TEXT)) AS source_key FROM production_order a0 JOIN bom_revision a1 ON a0.revision_id=a1.revision_id WHERE a0.actual_start_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a2.revision_id AS TEXT) AS case_id, 'Vehicle manufacturing completed' AS activity, a0.completed_at AS timestamp, 'vehicle/' || (CAST(a0.vehicle_id AS TEXT)) || '/vehicle_completed' AS occurrence_id, 'vehicle' AS source_table, (CAST(a0.vehicle_id AS TEXT)) AS source_key FROM vehicle a0 JOIN production_order a1 ON a0.prod_id=a1.prod_id JOIN bom_revision a2 ON a1.revision_id=a2.revision_id WHERE a0.completed_at IS NOT NULL AND (1=1)
) ORDER BY case_id,timestamp,activity,occurrence_id;
