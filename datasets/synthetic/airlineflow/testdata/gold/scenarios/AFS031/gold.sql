SELECT case_id, activity, timestamp FROM (
SELECT a1."bag_leg_id" AS case_id, 'checked bag acceptance' AS activity, a0."scanned_at" AS timestamp, 'bag_scans' AS source_table, json_array(a0."scan_id") AS source_record_id, 'scanned_at' AS source_timestamp_column, NULL AS occurrence_key FROM "bag_scans" a0 JOIN "bag_legs" a1 ON a0."bag_leg_id"=a1."bag_leg_id" WHERE a0."scanned_at" IS NOT NULL AND a0."scan_code"='B101'
UNION ALL
SELECT a1."bag_leg_id" AS case_id, 'checked bag loading into the aircraft hold' AS activity, a0."scanned_at" AS timestamp, 'bag_scans' AS source_table, json_array(a0."scan_id") AS source_record_id, 'scanned_at' AS source_timestamp_column, NULL AS occurrence_key FROM "bag_scans" a0 JOIN "bag_legs" a1 ON a0."bag_leg_id"=a1."bag_leg_id" WHERE a0."scanned_at" IS NOT NULL AND a0."scan_code"='B204'
);
