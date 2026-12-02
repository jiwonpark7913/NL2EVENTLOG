-- Evaluator-only; candidate reference. Terminal FK projection avoids redundant join.
SELECT case_id, activity, timestamp FROM (
SELECT t.passenger_id AS case_id, 'Bag Accepted' AS activity, e.scanned_at AS timestamp FROM bag_scans e JOIN bag_legs x ON e.bag_leg_id=x.bag_leg_id JOIN passenger_legs l ON x.leg_id=l.leg_id JOIN tickets t ON l.ticket_id=t.ticket_id WHERE e.scan_code='B101'
UNION ALL
SELECT t.passenger_id AS case_id, 'Bag Loaded' AS activity, e.scanned_at AS timestamp FROM bag_scans e JOIN bag_legs x ON e.bag_leg_id=x.bag_leg_id JOIN passenger_legs l ON x.leg_id=l.leg_id JOIN tickets t ON l.ticket_id=t.ticket_id WHERE e.scan_code='B204'
) ORDER BY case_id,timestamp,activity;
