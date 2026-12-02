-- Evaluator-only; candidate reference. Terminal FK projection avoids redundant join.
SELECT case_id, activity, timestamp FROM (
SELECT t.passenger_id AS case_id, 'Queue Entry' AS activity, e.observed_at AS timestamp FROM security_events e JOIN security_visits x ON e.visit_id=x.visit_id JOIN passenger_legs l ON x.leg_id=l.leg_id JOIN tickets t ON l.ticket_id=t.ticket_id WHERE e.point='Q'
UNION ALL
SELECT t.passenger_id AS case_id, 'Screening Start' AS activity, e.observed_at AS timestamp FROM security_events e JOIN security_visits x ON e.visit_id=x.visit_id JOIN passenger_legs l ON x.leg_id=l.leg_id JOIN tickets t ON l.ticket_id=t.ticket_id WHERE e.point='S'
UNION ALL
SELECT t.passenger_id AS case_id, 'Screening Complete' AS activity, e.observed_at AS timestamp FROM security_events e JOIN security_visits x ON e.visit_id=x.visit_id JOIN passenger_legs l ON x.leg_id=l.leg_id JOIN tickets t ON l.ticket_id=t.ticket_id WHERE e.point='C'
) ORDER BY case_id,timestamp,activity;
