SELECT case_id, activity, timestamp FROM (
SELECT CAST(a0.vehicle_id AS TEXT) AS case_id, 'Vehicle identity registered' AS activity, a0.registered_at AS timestamp, 'vehicle/' || (CAST(a0.vehicle_id AS TEXT)) || '/vehicle_registered' AS occurrence_id, 'vehicle' AS source_table, (CAST(a0.vehicle_id AS TEXT)) AS source_key FROM vehicle a0  WHERE a0.registered_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a1.vehicle_id AS TEXT) AS case_id, 'Body work completed' AS activity, a0.finished_at AS timestamp, 'vehicle_operation/' || (CAST(a0.run_id AS TEXT)) || '/body_finished' AS occurrence_id, 'vehicle_operation' AS source_table, (CAST(a0.run_id AS TEXT)) AS source_key FROM vehicle_operation a0 JOIN vehicle a1 ON a0.vehicle_id=a1.vehicle_id WHERE a0.finished_at IS NOT NULL AND (a0.operation_no=10)
UNION ALL
SELECT CAST(a1.vehicle_id AS TEXT) AS case_id, 'Painting completed' AS activity, a0.finished_at AS timestamp, 'vehicle_operation/' || (CAST(a0.run_id AS TEXT)) || '/paint_finished' AS occurrence_id, 'vehicle_operation' AS source_table, (CAST(a0.run_id AS TEXT)) AS source_key FROM vehicle_operation a0 JOIN vehicle a1 ON a0.vehicle_id=a1.vehicle_id WHERE a0.finished_at IS NOT NULL AND (a0.operation_no=20)
UNION ALL
SELECT CAST(a1.vehicle_id AS TEXT) AS case_id, 'Assembly completed' AS activity, a0.finished_at AS timestamp, 'vehicle_operation/' || (CAST(a0.run_id AS TEXT)) || '/assembly_finished' AS occurrence_id, 'vehicle_operation' AS source_table, (CAST(a0.run_id AS TEXT)) AS source_key FROM vehicle_operation a0 JOIN vehicle a1 ON a0.vehicle_id=a1.vehicle_id WHERE a0.finished_at IS NOT NULL AND (a0.operation_no=30)
UNION ALL
SELECT CAST(a1.vehicle_id AS TEXT) AS case_id, 'Production testing completed' AS activity, a0.finished_at AS timestamp, 'vehicle_operation/' || (CAST(a0.run_id AS TEXT)) || '/test_finished' AS occurrence_id, 'vehicle_operation' AS source_table, (CAST(a0.run_id AS TEXT)) AS source_key FROM vehicle_operation a0 JOIN vehicle a1 ON a0.vehicle_id=a1.vehicle_id WHERE a0.finished_at IS NOT NULL AND (a0.operation_no=40)
UNION ALL
SELECT CAST(a0.vehicle_id AS TEXT) AS case_id, 'Vehicle manufacturing completed' AS activity, a0.completed_at AS timestamp, 'vehicle/' || (CAST(a0.vehicle_id AS TEXT)) || '/vehicle_completed' AS occurrence_id, 'vehicle' AS source_table, (CAST(a0.vehicle_id AS TEXT)) AS source_key FROM vehicle a0  WHERE a0.completed_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a2.vehicle_id AS TEXT) AS case_id, 'Job confirmation posted' AS activity, a0.posted_at AS timestamp, 'production_confirmation/' || (CAST(a0.report_id AS TEXT)) || '/job_posted' AS occurrence_id, 'production_confirmation' AS source_table, (CAST(a0.report_id AS TEXT)) AS source_key FROM production_confirmation a0 JOIN vehicle_operation a1 ON a0.run_id=a1.run_id JOIN vehicle a2 ON a1.vehicle_id=a2.vehicle_id WHERE a0.posted_at IS NOT NULL AND (a0.confirmation_type='U')
) ORDER BY case_id,timestamp,activity,occurrence_id;
