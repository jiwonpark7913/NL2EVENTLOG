-- Evaluator-only L20 supplementary reference; not part of the L15 main panel.
SELECT case_id, activity, timestamp FROM (
SELECT a.airline_id AS case_id, 'Bag Accepted' AS activity, e.scanned_at AS timestamp FROM bag_scans e JOIN bag_legs x ON e.bag_leg_id=x.bag_leg_id JOIN passenger_legs l ON x.leg_id=l.leg_id JOIN flight_dispatch d ON l.flight_id=d.flight_id JOIN aircraft a ON d.tail_id=a.tail_id WHERE e.scan_code='B101'
UNION ALL
SELECT a.airline_id AS case_id, 'Bag Loaded' AS activity, e.scanned_at AS timestamp FROM bag_scans e JOIN bag_legs x ON e.bag_leg_id=x.bag_leg_id JOIN passenger_legs l ON x.leg_id=l.leg_id JOIN flight_dispatch d ON l.flight_id=d.flight_id JOIN aircraft a ON d.tail_id=a.tail_id WHERE e.scan_code='B204'
) ORDER BY case_id,timestamp,activity;
