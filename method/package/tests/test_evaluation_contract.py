"""Regress typed witness compatibility and frozen evaluation denominators."""

import sqlite3
from contextlib import closing

from nl2eventlog.evaluation.activity_metrics import adjudicated, partition
from nl2eventlog.evaluation.occurrences import OccurrenceNormalizer
from nl2eventlog.evaluation.scoring import score_log, summarize
from nl2eventlog.evaluation.witness import output_id, projection_rows


def test_current_typed_compiler_witness_matches_unchanged_reference():
    """PURPOSE: Exercise native keys and code IDs alongside old independently authored Gold.
    INPUT: Colliding key spellings stored as different SQLite types. OUTPUT: Exact native witnesses only.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY);
            CREATE TABLE observations(id PRIMARY KEY, case_id TEXT, stamp TEXT);
            INSERT INTO cases VALUES ('C');
            INSERT INTO observations VALUES (1,'C','2026-01-01 00:00:00'),
                 ('1','C','2026-01-01 00:00:00'),(2.0,'C','2026-01-01 00:00:00'),
                 ('2.0','C','2026-01-01 00:00:00');
        """)
        gold_sql = """SELECT case_id, 'Observed' AS activity, stamp AS timestamp,
               'observations' AS source_table, id AS source_record_id, 'stamp' AS source_timestamp_column
               FROM observations"""
        native_sql = """SELECT case_id, 'Observed' AS activity, stamp AS timestamp,
               'observations' AS source_table, json_array(id) AS source_record_id,
               'stamp' AS source_timestamp_column, 'E:typed:integer:1' AS source_event_definition_id,
               json_array('observations',json_array(id),'row_event:TS:observations.stamp') AS source_occurrence_id
               FROM observations"""
        evaluator = OccurrenceNormalizer(db, 'UTC')
        reviews = [{'gold': 'Observed', 'predicted': 'Observed', 'source_table': 'observations',
                    'clock': 'stamp', 'occurrence': '', 'verdict': 'equivalent',
                    'reason': 'exact_semantic_match', 'justification': 'The two labels denote the same observed event.'}]
        gold = projection_rows(db, gold_sql)
        reference = {'case_table': 'cases', 'sql': gold_sql, 'activity_reviews': reviews}
        def grade(sql, encoding):
            """PURPOSE: Score one saved compiler encoding. INPUT: SQL and key policy. OUTPUT: Per-query grade."""
            identity = {'key_encoding': encoding} if encoding else {}
            rows = projection_rows(db, sql)
            return score_log({'status': 'accepted', 'source_format': 'nl2eventlog_compiler_v1',
                 'case': {'table': 'cases'}, 'rows': rows, 'sql': sql, 'es': {
                     'event_sources': {'fixture': {'table': 'observations', 'encoding': 'row',
                                                  'event_identity': identity}}}},
                 evaluator, reference, gold)
        exact = grade(native_sql, 'sqlite_scalar')
        assert exact['extraction']['true_positive'] == 4
        assert exact['event_log']['joint'] == 'confirmed_exact'
        legacy_sql = native_sql.replace('json_array(id)', 'json_array(CAST(id AS TEXT))')
        legacy = grade(legacy_sql, None)
        assert legacy['extraction']['true_positive'] == 0
        assert legacy['unwitnessed_prediction_events'] == 4
        forbidden = native_sql.replace(
            "json_array('observations',json_array(id)", "json_array('observations',json_array(CAST(id AS TEXT))")
        assert grade(forbidden, 'sqlite_scalar')['extraction']['true_positive'] == 2
    assert output_id({'source_record_id': 1}) != output_id({'source_record_id': 1.0})


def test_refinement_and_mixed_partition_are_diagnostics():
    """PURPOSE: Keep grouping labels independent from business equivalence and multiplicity.
    INPUT: A split-only partition, a mixed partition and reviewed edge decisions. OUTPUT: Independent grades.
    """
    def shape(gold, predicted):
        """PURPOSE: Represent one unique witnessed coordinate. INPUT: Labels. OUTPUT: Singleton multisets."""
        return ((((gold,), 1),), (((predicted,), 1),), 1)
    refinement = partition(True, [shape('Load', 'Begin'), shape('Load', 'Finish')])
    assert refinement['relationship'] == 'refinement' and not refinement['exact']
    mixed = partition(True, [shape('Load', 'Begin'), shape('Load', 'Finish'), shape('Unload', 'Finish')])
    assert mixed['relationship'] == 'mixed' and (mixed['splits'], mixed['merges']) == (1, 1)
    condition = {'extraction': {'exact_match': True}, 'gold_events': 2, 'predicted_events': 2,
        'source_buckets': [{'gold': [1], 'predicted': [1], 'edges': [(0, 0, name)], 'coordinates': 1}
                           for name in ('narrower', 'synonym')]}
    assert adjudicated(condition, {'synonym': 'equivalent'})['joint'] == 'unresolved'
    judgment = adjudicated(condition, {'narrower': 'non_equivalent', 'synonym': 'equivalent'})
    assert judgment['lower']['tp'] == judgment['upper']['tp'] == 1
    assert judgment['joint'] == 'confirmed_non_exact'


def test_wrong_acceptance_uses_registered_runs_and_reports_two_dimensions():
    """PURPOSE: Preserve the same denominator for settled and unresolved acceptance errors.
    INPUT: Registered accepted, failed, and not-run cases. OUTPUT: Physical and joint rates with bounds.
    """
    accepted = [
        {'status': 'accepted', 'accepted': True, 'answerable': False},
        {'status': 'accepted', 'accepted': True, 'answerable': True,
         'extraction': {'exact_match': True, 'true_positive': 1, 'predicted_events': 1, 'gold_events': 1, 'f1': 1.0},
         'event_log': {'joint': 'unresolved',
                       'lower': {'tp': 0, 'predicted': 1, 'gold': 1, 'f1': 0.0},
                       'upper': {'tp': 1, 'predicted': 1, 'gold': 1, 'f1': 1.0}}},
    ]
    result = summarize([*accepted, {'status': 'not_run', 'accepted': False, 'answerable': False}])
    joint = result['wrong_acceptance_rate']
    assert joint['denominator'] == 3 and joint['value'] is None
    assert joint['registered_cohort_lower'] == 1 / 3 and joint['registered_cohort_upper'] == 2 / 3
    assert result['extraction_wrong_acceptance_rate']['value'] == 1 / 3


def test_activity_review_tracks_output_wide_uses_of_the_same_expression():
    """PURPOSE: Keep a contextually broader use from borrowing a narrower reviewed decision.
    INPUT: One raw label with two witnessed carrier uses. OUTPUT: Context-bound adjudication.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY);
            CREATE TABLE observations(id INTEGER PRIMARY KEY, case_id TEXT, stamp TEXT, carrier);
            INSERT INTO cases VALUES ('C');
            INSERT INTO observations VALUES (1,'C','2026-01-01 00:00:00',1),
                 (2,'C','2026-01-01 00:01:00','1');
        """)
        projection = """SELECT case_id, 'Observed' AS activity, stamp AS timestamp,
            'observations' AS source_table, id AS source_record_id, 'stamp' AS source_timestamp_column
            FROM observations"""
        gold = projection_rows(db, projection)
        context = {'source_table': 'observations', 'clock': 'stamp', 'occurrence': '',
                   'carrier_values': {'carrier': 1}}
        verdict = {'gold': 'Observed', 'predicted': 'Observed', **context,
                   'predicted_source_contexts': [context], 'verdict': 'equivalent',
                   'reason': 'exact_semantic_match', 'justification': 'The reviewed use is confined to the integer carrier.'}
        reference = {'case_table': 'cases', 'sql': projection, 'carrier_columns': {'observations': ['carrier']},
                     'activity_reviews': [verdict]}
        result = score_log({'status': 'accepted', 'case': {'table': 'cases'},
                            'rows': gold, 'sql': projection},
                           OccurrenceNormalizer(db, 'UTC'), reference, gold)
    assert result['extraction']['exact_match']
    assert result['event_log']['joint'] == 'unresolved'
    assert len(result['review_pairs']) == 2
    for pair in result['review_pairs']:
        assert pair['verdict'] == 'insufficient_evidence'
        assert [use['carrier_values']['carrier'] for use in pair['predicted_source_contexts']] == ['1', 1]


def test_invalid_witness_projection_is_a_wrong_acceptance():
    """PURPOSE: Distinguish a witnessed output contract failure from a replay timeout.
    INPUT: Accepted receipt without source columns in its replay. OUTPUT: Confirmed wrong acceptance.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY);
            CREATE TABLE observations(id INTEGER PRIMARY KEY, case_id TEXT, stamp TEXT);
            INSERT INTO cases VALUES ('C');
            INSERT INTO observations VALUES (1,'C','2026-01-01 00:00:00');
        """)
        gold_sql = """SELECT case_id, 'Observed' AS activity, stamp AS timestamp,
            'observations' AS source_table, id AS source_record_id, 'stamp' AS source_timestamp_column
            FROM observations"""
        gold = projection_rows(db, gold_sql)
        output_sql = "SELECT case_id, 'Observed' AS activity, stamp AS timestamp FROM observations"
        result = score_log({'status': 'accepted', 'case': {'table': 'cases'}, 'rows': gold, 'sql': output_sql},
                           OccurrenceNormalizer(db, 'UTC'), {'case_table': 'cases', 'sql': gold_sql}, gold)
    assert [replay['status'] for replay in result['replays']] == ['invalid_projection']
    assert not result['physical_replay_unresolved']
    assert summarize([result])['wrong_acceptance_rate']['value'] == 1


def test_direct_three_columns_reconstruct_ties_and_reject_wrong_clock():
    """PURPOSE: Validate original Direct SQL with equal projected triples and known wrong bindings.
    INPUT: Independent rows and two different clocks with the same original value. OUTPUT: Exact or disproven scores.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY);
            CREATE TABLE unrelated(id TEXT PRIMARY KEY, stamp TEXT);
            CREATE TABLE observations(id INTEGER PRIMARY KEY, case_id TEXT, stamp TEXT, planned TEXT);
            INSERT INTO cases VALUES('C');
            INSERT INTO unrelated VALUES('C','2026-01-01 00:00:00');
            INSERT INTO observations VALUES
                (1,'C','2026-01-01 00:00:00','2026-01-01 00:00:00'),
                (2,'C','2026-01-01 00:00:00','2026-01-01 00:00:00');
        """)
        sql = """SELECT case_id AS case_id, 'Observed' AS activity, stamp AS timestamp FROM observations"""
        gold_sql = sql.replace(' FROM observations', """, 'observations' AS source_table, id AS source_record_id,
               'stamp' AS source_timestamp_column FROM observations""")
        gold = projection_rows(db, gold_sql)
        reference = {'case_table': 'cases', 'sql': gold_sql}
        evaluator = OccurrenceNormalizer(db, 'UTC')
        def grade(query):
            """PURPOSE: Grade original triples. INPUT: Unmodified Direct SQL. OUTPUT: Production score."""
            return score_log({'status': 'accepted', 'source_format': 'direct_triples', 'sql': query,
                              'rows': projection_rows(db, query, triples=True)}, evaluator, reference, gold)
        exact = grade(sql)
        assert exact['extraction']['true_positive'] == 2
        assert exact['activity_partition']['exact']
        wrong = grade(sql.replace('stamp AS timestamp', 'planned AS timestamp'))
        assert wrong['extraction_exact'] == 'confirmed_non_exact' and wrong['extraction_upper']['f1'] == 0
        missing = grade(sql + ' WHERE id=1')
        assert missing['extraction']['f1'] == 2 / 3 and missing['extraction']['true_positive'] == 1
        duplicate = grade(sql + ' WHERE id=1 UNION ALL ' + sql + ' WHERE id=1')
        assert duplicate['extraction']['true_positive'] == 1 and duplicate['extraction_upper']['true_positive'] == 1
        wrong_case = grade("SELECT id AS case_id, 'Observed' AS activity, stamp AS timestamp FROM unrelated")
        assert wrong_case['extraction_upper']['true_positive'] == 0


def test_unverified_bounds_keep_known_matches_and_exclude_wrong_rows():
    """PURPOSE: Bound partial replay evidence without dropping confirmed credit or recycling Gold capacity.
    INPUT: One proven clock, one projected transformation, one disproven clock. OUTPUT: Distinct F1/Exact bounds.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY);
            CREATE TABLE observations(id INTEGER PRIMARY KEY, case_id TEXT, stamp TEXT, planned TEXT);
            INSERT INTO cases VALUES('C');
            INSERT INTO observations VALUES
                (1,'C','2026-01-01 00:00:00','2026-01-01 00:00:00'),
                (2,'C','2026-01-01 00:00:01','2026-01-01 00:00:01');
        """)
        gold_sql = """SELECT case_id, 'Observed' AS activity, stamp AS timestamp, 'observations' AS source_table,
               id AS source_record_id, 'stamp' AS source_timestamp_column FROM observations"""
        gold = projection_rows(db, gold_sql)
        sql = """SELECT case_id, 'Observed' AS activity,
            CASE WHEN id=1 THEN stamp ELSE substr(stamp,1,19) END AS timestamp FROM observations
            WHERE datetime(stamp) < '2027-01-01'"""
        receipt = {'status': 'accepted', 'source_format': 'direct_triples', 'sql': sql,
                   'rows': projection_rows(db, sql, triples=True)}
        result = score_log(receipt, OccurrenceNormalizer(db, 'UTC'), {'case_table': 'cases', 'sql': gold_sql}, gold)
        assert result['extraction']['f1'] == 0.5 and result['extraction_upper']['f1'] == 1
        assert result['extraction_exact'] == 'unresolved'
        assert result['event_log']['upper']['f1'] == 1
        cohort = summarize([result, score_log({'status': 'failed'}, OccurrenceNormalizer(db, 'UTC'),
                                              {'case_table': 'cases', 'sql': gold_sql}, gold)])
        assert cohort['extraction_accuracy_bounds']['registered_cohort_lower'] == 0
        assert cohort['extraction_accuracy_bounds']['registered_cohort_upper'] == 0.5
        assert cohort['extraction_wrong_acceptance_rate']['registered_cohort_upper'] == 0.5
        assert result['activity_partition']['status'] == 'ineligible_extraction'
        from hashlib import sha256
        reviewed = {'case_table': 'cases', 'sql': gold_sql, 'witness_reviews': {sha256(sql.encode()).hexdigest(): {
            'review_id': 'fixture-review', 'verdict': 'verified',
            'rationale': 'The second branch strips only fractional seconds from the same stored clock.',
            'auxiliary_sql': gold_sql + ' WHERE id=2'}}}
        assert score_log(receipt, OccurrenceNormalizer(db, 'UTC'), reviewed, gold)['extraction']['exact_match']
        assert receipt['sql'] == sql


def test_direct_adapter_keeps_original_sql_and_three_columns():
    """PURPOSE: Exercise the live baseline entry point without a model API.
    INPUT: Fixed structured completion and SQLite. OUTPUT: Original SQL and exactly three public columns.
    """
    from types import SimpleNamespace
    from nl2eventlog.evaluation.direct_baseline import run_direct

    query = "SELECT 'C' AS case_id, 'Started' AS activity, '2026-01-01T00:00:00' AS timestamp"
    reply = SimpleNamespace(usage=None, choices=[SimpleNamespace(message=SimpleNamespace(
        content='{"status":"sql","sql":"' + query + '","reason":"","evidence":[]}'))])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: reply)))
    with closing(sqlite3.connect(':memory:')) as db:
        result = run_direct(client, 'fixed', db, 'Find the event', {})
    assert result['status'] == 'accepted' and result['sql'] == query
    assert tuple(result['rows'][0]) == ('case_id', 'activity', 'timestamp')


def test_reviewed_refund_refinement_mixed_and_requested_distinction():
    """PURPOSE: Evaluate the same witnessed refund occurrences under two request granularities.
    INPUT: Independent reason codes and request-specific blind judgments. OUTPUT: Joint and partition verdicts.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE orders(id TEXT PRIMARY KEY);
            CREATE TABLE refunds(id INTEGER PRIMARY KEY, case_id TEXT, stamp TEXT, reason TEXT);
            INSERT INTO orders VALUES('O');
            INSERT INTO refunds VALUES(1,'O','2026-01-01 00:00:00','return'),
                                      (2,'O','2026-01-01 00:00:00','undelivered');
        """)
        base = """SELECT case_id, {activity} AS activity, stamp AS timestamp, 'refunds' AS source_table,
            id AS source_record_id, 'stamp' AS source_timestamp_column FROM refunds"""
        generic = "'Refund Completed'"
        mixed = "CASE WHEN reason='return' THEN 'Return Refund Completed' ELSE 'Refund Completed' END"
        specific = "CASE WHEN reason='return' THEN 'Return Refund Completed' ELSE 'Undelivered Refund Completed' END"
        wrong = "CASE WHEN reason='return' THEN 'Undelivered Refund Completed' ELSE 'Refund Completed' END"
        evaluator = OccurrenceNormalizer(db, 'UTC')

        def grade(reference_expression, predicted_expression, allow_mixed):
            """PURPOSE: Simulate settled reviewer input. INPUT: Expressions and requested grain. OUTPUT: Actual scorer."""
            gold_sql, sql = (base.format(activity=e) for e in (reference_expression, predicted_expression))
            gold, rows = (projection_rows(db, query) for query in (gold_sql, sql))
            reference = {'case_table': 'orders', 'sql': gold_sql, 'carrier_columns': {'refunds': ['reason']}}
            outcome = {'status': 'accepted', 'sql': sql, 'rows': rows, 'case': {'table': 'orders'}}
            pairs = score_log(outcome, evaluator, reference, gold)['review_pairs']
            reviews = []
            for pair in pairs:
                prediction, reason = pair['predicted'], pair['carrier_values']['reason']
                correct = prediction == pair['gold'] or (allow_mixed and
                    prediction == {'return': 'Return Refund Completed', 'undelivered': 'Undelivered Refund Completed'}[reason])
                reviews.append({**pair, 'verdict': 'equivalent' if correct else 'non_equivalent',
                     'reason': ('supported_activity_refinement' if correct else 'activity_granularity_error'),
                     'justification': 'The request and source record define whether this refund reason must be expressed.'})
            return score_log(outcome, evaluator, {**reference, 'activity_reviews': reviews}, gold)

        mixed_result = grade(generic, mixed, True)
        assert mixed_result['event_log']['joint'] == 'confirmed_exact'
        assert mixed_result['activity_partition']['relationship'] == 'refinement'
        assert grade(generic, specific, True)['event_log']['joint'] == 'confirmed_exact'
        strict = grade(specific, mixed, False)
        assert strict['extraction']['exact_match'] and strict['event_log']['lower']['f1'] == 0.5
        assert strict['event_log']['joint'] == 'confirmed_non_exact'
        assert grade(generic, wrong, True)['event_log']['joint'] == 'confirmed_non_exact'


def test_joint_upper_can_use_gold_already_matched_only_physically():
    """PURPOSE: Use distinct residual capacity for physical and joint matching.
    INPUT: One physical match with a known wrong label plus one unverified possible match.
    OUTPUT: One joint upper match and no double credit.
    """
    bucket = {'gold': [1], 'predicted': [1], 'edges': [(0, 0, 'incorrect')], 'coordinates': 1,
              'unverified_group': 'eligible'}
    result = adjudicated({'gold_events': 1, 'predicted_events': 2,
                          'physical_status': 'confirmed_non_exact',
                          'eligible_gold_by_group': {'eligible': 1},
                          'unverified_predicted_by_group': {'eligible': 1},
                          'source_buckets': [bucket]}, {'incorrect': 'non_equivalent'})
    assert result['lower']['tp'] == 0
    assert result['upper']['tp'] == 1 and result['upper']['f1'] == 2 / 3
    assert result['joint'] == 'confirmed_non_exact'


def test_direct_foreign_identity_is_not_the_case_even_when_output_values_match():
    """PURPOSE: Distinguish a declared foreign object's ID from a coincidentally equal Case ID.
    INPUT: Independently attributed observations with different ticket and asset references.
    OUTPUT: Identical triples produce verified Exact for the ticket and confirmed failure for the asset.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE tickets(ticket_id TEXT PRIMARY KEY);
            CREATE TABLE assets(asset_id TEXT PRIMARY KEY);
            CREATE TABLE observations(id INTEGER PRIMARY KEY,
                ticket_id TEXT REFERENCES tickets(ticket_id),
                asset_id TEXT REFERENCES assets(asset_id), stamp TEXT);
            INSERT INTO tickets VALUES ('same');
            INSERT INTO assets VALUES ('same');
            INSERT INTO observations VALUES (1,'same','same','2026-01-01 00:00:00');
        """)
        sql = "SELECT ticket_id AS case_id, 'Observed' AS activity, stamp AS timestamp FROM observations"
        wrong = sql.replace('ticket_id AS case_id', 'asset_id AS case_id')
        gold_sql = sql.replace(' FROM observations', """,
            'observations' AS source_table, id AS source_record_id, 'stamp' AS source_timestamp_column
            FROM observations""")
        gold = projection_rows(db, gold_sql)
        rows = projection_rows(db, sql, triples=True)
        assert rows == projection_rows(db, wrong, triples=True)
        ref = {'case_table': 'tickets', 'sql': gold_sql}
        def grade(query):
            """PURPOSE: Score one original projection. INPUT: Direct SQL producing the fixture's triple. OUTPUT: Grade."""
            return score_log({'status': 'accepted', 'source_format': 'direct_triples', 'sql': query, 'rows': rows},
                             OccurrenceNormalizer(db, 'UTC'), ref, gold)
        assert grade(sql)['extraction_exact'] == 'confirmed_exact'
        rejected = grade(wrong)
        assert rejected['extraction_exact'] == 'confirmed_non_exact'
        assert rejected['extraction_upper']['true_positive'] == 0
        compound = wrong + ' WHERE id = 1 UNION ALL ' + wrong + ' WHERE id = 2'
        assert projection_rows(db, compound, triples=True) == rows
        uncertain = grade(compound)
        assert uncertain['extraction_exact'] == 'unresolved'
        assert uncertain['extraction']['true_positive'] == 0
        assert uncertain['extraction_upper']['true_positive'] == 1
        join = (' FROM observations AS o JOIN tickets AS t ON t.ticket_id = o.ticket_id')
        for field, expected in (('o.asset_id', 'confirmed_non_exact'), ('t.ticket_id', 'confirmed_exact')):
            joined = f"SELECT {field} AS case_id, 'Observed' AS activity, o.stamp AS timestamp" + join
            assert projection_rows(db, joined, triples=True) == rows
            assert grade(joined)['extraction_exact'] == expected


def test_direct_shared_primary_key_can_explicitly_reference_the_case():
    """PURPOSE: Accept an explicit Case FK even when it is also the source PK.
    INPUT: Independent ticket and per-ticket observation with a shared, declared key.
    OUTPUT: The ticket-attributed occurrence is physically Exact.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE tickets(ticket_id TEXT PRIMARY KEY);
            CREATE TABLE ticket_observations(
                ticket_id TEXT PRIMARY KEY REFERENCES tickets(ticket_id), stamp TEXT
            );
            INSERT INTO tickets VALUES ('T01');
            INSERT INTO ticket_observations VALUES ('T01','2026-01-01 00:00:00');
        """)
        sql = "SELECT ticket_id AS case_id, 'Observed' AS activity, stamp AS timestamp FROM ticket_observations"
        gold_sql = sql.replace(' FROM ticket_observations', """,
            'ticket_observations' AS source_table, ticket_id AS source_record_id,
            'stamp' AS source_timestamp_column FROM ticket_observations""")
        rows = projection_rows(db, sql, triples=True)
        resolved = score_log({'status': 'accepted', 'source_format': 'direct_triples', 'sql': sql, 'rows': rows},
                             OccurrenceNormalizer(db, 'UTC'), {'case_table': 'tickets', 'sql': gold_sql},
                             projection_rows(db, gold_sql))
        assert resolved['extraction_exact'] == 'confirmed_exact'
