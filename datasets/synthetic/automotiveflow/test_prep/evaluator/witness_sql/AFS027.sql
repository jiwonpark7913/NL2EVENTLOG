SELECT a0."change_id" AS case_id, 'Engineering change requested' AS activity, a0."requested_at" AS timestamp, 'engineering_change' AS source_table, a0."change_id" AS source_record_id, 'requested_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "engineering_change" WHERE (1=1)) a0  WHERE a0."requested_at" IS NOT NULL
UNION ALL
SELECT a0."change_id" AS case_id, 'Engineering change reviewed' AS activity, a0."reviewed_at" AS timestamp, 'engineering_change' AS source_table, a0."change_id" AS source_record_id, 'reviewed_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "engineering_change" WHERE (1=1)) a0  WHERE a0."reviewed_at" IS NOT NULL
UNION ALL
SELECT a0."change_id" AS case_id, 'Engineering change approved' AS activity, a0."approved_at" AS timestamp, 'engineering_change' AS source_table, a0."change_id" AS source_record_id, 'approved_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "engineering_change" WHERE (1=1)) a0  WHERE a0."approved_at" IS NOT NULL
UNION ALL
SELECT a0."change_id" AS case_id, 'Engineering change rejected' AS activity, a0."rejected_at" AS timestamp, 'engineering_change' AS source_table, a0."change_id" AS source_record_id, 'rejected_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "engineering_change" WHERE (1=1)) a0  WHERE a0."rejected_at" IS NOT NULL
UNION ALL
SELECT a1."change_id" AS case_id, 'BOM revision created' AS activity, a0."created_at" AS timestamp, 'bom_revision' AS source_table, a0."revision_id" AS source_record_id, 'created_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "bom_revision" WHERE (1=1)) a0 JOIN "engineering_change" a1 ON a0."change_id"=a1."change_id" WHERE a0."created_at" IS NOT NULL
UNION ALL
SELECT a1."change_id" AS case_id, 'BOM revision released' AS activity, a0."released_at" AS timestamp, 'bom_revision' AS source_table, a0."revision_id" AS source_record_id, 'released_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "bom_revision" WHERE (1=1)) a0 JOIN "engineering_change" a1 ON a0."change_id"=a1."change_id" WHERE a0."released_at" IS NOT NULL
UNION ALL
SELECT a0."change_id" AS case_id, 'Engineering change implemented' AS activity, a0."implemented_at" AS timestamp, 'engineering_change' AS source_table, a0."change_id" AS source_record_id, 'implemented_at' AS source_timestamp_column, NULL AS occurrence_key FROM (SELECT * FROM "engineering_change" WHERE (1=1)) a0  WHERE a0."implemented_at" IS NOT NULL
ORDER BY case_id, timestamp, activity, source_table, source_record_id, source_timestamp_column;
