SELECT case_id, activity, timestamp FROM (
SELECT CAST(a1.run_id AS TEXT) AS case_id, 'Individual job dispatched' AS activity, a0.assigned_at AS timestamp, 'job_dispatch/' || (CAST(a0.run_id AS TEXT) || ':' || CAST(a0.dispatch_no AS TEXT)) || '/job_assigned' AS occurrence_id, 'job_dispatch' AS source_table, (CAST(a0.run_id AS TEXT) || ':' || CAST(a0.dispatch_no AS TEXT)) AS source_key FROM job_dispatch a0 JOIN vehicle_operation a1 ON a0.run_id=a1.run_id WHERE a0.assigned_at IS NOT NULL AND (1=1)
UNION ALL
SELECT CAST(a0.run_id AS TEXT) AS case_id, 'Body work completed' AS activity, a0.finished_at AS timestamp, 'vehicle_operation/' || (CAST(a0.run_id AS TEXT)) || '/body_finished' AS occurrence_id, 'vehicle_operation' AS source_table, (CAST(a0.run_id AS TEXT)) AS source_key FROM vehicle_operation a0  WHERE a0.finished_at IS NOT NULL AND (a0.operation_no=10)
UNION ALL
SELECT CAST(a0.run_id AS TEXT) AS case_id, 'Painting completed' AS activity, a0.finished_at AS timestamp, 'vehicle_operation/' || (CAST(a0.run_id AS TEXT)) || '/paint_finished' AS occurrence_id, 'vehicle_operation' AS source_table, (CAST(a0.run_id AS TEXT)) AS source_key FROM vehicle_operation a0  WHERE a0.finished_at IS NOT NULL AND (a0.operation_no=20)
UNION ALL
SELECT CAST(a0.run_id AS TEXT) AS case_id, 'Assembly completed' AS activity, a0.finished_at AS timestamp, 'vehicle_operation/' || (CAST(a0.run_id AS TEXT)) || '/assembly_finished' AS occurrence_id, 'vehicle_operation' AS source_table, (CAST(a0.run_id AS TEXT)) AS source_key FROM vehicle_operation a0  WHERE a0.finished_at IS NOT NULL AND (a0.operation_no=30)
UNION ALL
SELECT CAST(a0.run_id AS TEXT) AS case_id, 'Production testing completed' AS activity, a0.finished_at AS timestamp, 'vehicle_operation/' || (CAST(a0.run_id AS TEXT)) || '/test_finished' AS occurrence_id, 'vehicle_operation' AS source_table, (CAST(a0.run_id AS TEXT)) AS source_key FROM vehicle_operation a0  WHERE a0.finished_at IS NOT NULL AND (a0.operation_no=40)
UNION ALL
SELECT CAST(a1.run_id AS TEXT) AS case_id, 'Job completion reported' AS activity, a0.reported_at AS timestamp, 'production_confirmation/' || (CAST(a0.report_id AS TEXT)) || '/job_reported' AS occurrence_id, 'production_confirmation' AS source_table, (CAST(a0.report_id AS TEXT)) AS source_key FROM production_confirmation a0 JOIN vehicle_operation a1 ON a0.run_id=a1.run_id WHERE a0.reported_at IS NOT NULL AND (a0.confirmation_type='U')
UNION ALL
SELECT CAST(a1.run_id AS TEXT) AS case_id, 'Job confirmation posted' AS activity, a0.posted_at AS timestamp, 'production_confirmation/' || (CAST(a0.report_id AS TEXT)) || '/job_posted' AS occurrence_id, 'production_confirmation' AS source_table, (CAST(a0.report_id AS TEXT)) AS source_key FROM production_confirmation a0 JOIN vehicle_operation a1 ON a0.run_id=a1.run_id WHERE a0.posted_at IS NOT NULL AND (a0.confirmation_type='U')
) ORDER BY case_id,timestamp,activity,occurrence_id;
