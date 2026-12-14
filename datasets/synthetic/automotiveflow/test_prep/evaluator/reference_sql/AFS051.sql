SELECT case_id, activity, timestamp FROM (
SELECT CAST(a1.revision_id AS TEXT) AS case_id, 'Engineering change requested' AS activity, a0.requested_at AS timestamp, 'engineering_change/' || (CAST(a0.change_id AS TEXT)) || '/change_requested' AS occurrence_id, 'engineering_change' AS source_table, (CAST(a0.change_id AS TEXT)) AS source_key FROM engineering_change a0 JOIN bom_revision a1 ON a0.change_id=a1.change_id WHERE a0.requested_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a1.revision_id AS TEXT) AS case_id, 'Engineering change reviewed' AS activity, a0.reviewed_at AS timestamp, 'engineering_change/' || (CAST(a0.change_id AS TEXT)) || '/change_reviewed' AS occurrence_id, 'engineering_change' AS source_table, (CAST(a0.change_id AS TEXT)) AS source_key FROM engineering_change a0 JOIN bom_revision a1 ON a0.change_id=a1.change_id WHERE a0.reviewed_at IS NOT NULL AND (1=1)
UNION ALL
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
SELECT CAST(a1.revision_id AS TEXT) AS case_id, 'Batch manufacturing completed' AS activity, a0.actual_finish_at AS timestamp, 'production_order/' || (CAST(a0.prod_id AS TEXT)) || '/prod_finished' AS occurrence_id, 'production_order' AS source_table, (CAST(a0.prod_id AS TEXT)) AS source_key FROM production_order a0 JOIN bom_revision a1 ON a0.revision_id=a1.revision_id WHERE a0.actual_finish_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a1.revision_id AS TEXT) AS case_id, 'Production order closed' AS activity, a0.closed_at AS timestamp, 'production_order/' || (CAST(a0.prod_id AS TEXT)) || '/prod_closed' AS occurrence_id, 'production_order' AS source_table, (CAST(a0.prod_id AS TEXT)) AS source_key FROM production_order a0 JOIN bom_revision a1 ON a0.revision_id=a1.revision_id WHERE a0.closed_at IS NOT NULL AND (1=1)
) ORDER BY case_id,timestamp,activity,occurrence_id;
