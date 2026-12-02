-- Evaluator-only L20 supplementary reference; not part of the L15 main panel.
SELECT case_id, activity, timestamp FROM (
SELECT a.airline_id AS case_id, 'Queue Entry' AS activity, e.observed_at AS timestamp FROM security_events e JOIN security_visits x ON e.visit_id=x.visit_id JOIN passenger_legs l ON x.leg_id=l.leg_id JOIN flight_dispatch d ON l.flight_id=d.flight_id JOIN aircraft a ON d.tail_id=a.tail_id WHERE e.point='Q'
UNION ALL
SELECT a.airline_id AS case_id, 'Screening Start' AS activity, e.observed_at AS timestamp FROM security_events e JOIN security_visits x ON e.visit_id=x.visit_id JOIN passenger_legs l ON x.leg_id=l.leg_id JOIN flight_dispatch d ON l.flight_id=d.flight_id JOIN aircraft a ON d.tail_id=a.tail_id WHERE e.point='S'
UNION ALL
SELECT a.airline_id AS case_id, 'Screening Complete' AS activity, e.observed_at AS timestamp FROM security_events e JOIN security_visits x ON e.visit_id=x.visit_id JOIN passenger_legs l ON x.leg_id=l.leg_id JOIN flight_dispatch d ON l.flight_id=d.flight_id JOIN aircraft a ON d.tail_id=a.tail_id WHERE e.point='C'
) ORDER BY case_id,timestamp,activity;
