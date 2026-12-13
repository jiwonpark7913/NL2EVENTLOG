"""Regress typed witness compatibility and frozen evaluation denominators."""

import json
import math
import sqlite3
from contextlib import closing

from nl2eventlog.common.artifacts import digest
from nl2eventlog.evaluation.activity_metrics import adjudicated, partition
from nl2eventlog.evaluation.occurrences import OccurrenceNormalizer
from nl2eventlog.evaluation.scoring import evaluate, score_log, summarize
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
            CREATE TABLE observations(id INTEGER PRIMARY KEY, case_id TEXT REFERENCES cases(id), stamp TEXT, planned TEXT);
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
        prefix = ' /* archived SELECT */\n-- retained original SQL\n /* second comment */ '
        assert grade(prefix + sql)['extraction_exact'] == 'confirmed_exact'
        assert grade(prefix + sql.replace('stamp AS timestamp', 'planned AS timestamp'))[
            'extraction_exact'] == 'confirmed_non_exact'
        assert evaluator.lineage_plan('/* first */ PRAGMA table_info(cases); /* second */ ' + sql) == (None, None)
        missing = grade(sql + ' WHERE id=1')
        assert missing['extraction']['f1'] == 2 / 3 and missing['extraction']['true_positive'] == 1
        duplicate = grade(sql + ' WHERE id=1 UNION ALL ' + sql + ' WHERE id=1')
        assert duplicate['extraction']['true_positive'] == 1 and duplicate['extraction_upper']['true_positive'] == 1
        wrong_case = grade("SELECT id AS case_id, 'Observed' AS activity, stamp AS timestamp FROM unrelated")
        assert wrong_case['extraction_upper']['true_positive'] == 0


def test_evaluate_preserves_ordered_reviewed_case_key_from_json(tmp_path):
    """PURPOSE: Exercise JSON composite Case keys through public evaluate.
    INPUT: Two typed key components and a reviewed bijection. OUTPUT: Not-run result with verified key input.
    """
    database = tmp_path / 'database.sqlite'
    with closing(sqlite3.connect(database)) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY, region TEXT, sequence INTEGER);
            INSERT INTO cases VALUES ('C','west',2),('D','east',1);
        """)
    manifest = tmp_path / 'reference.json'
    manifest.write_text(json.dumps({'timezone': 'UTC', 'database_sha256': digest(database), 'queries': [{
        'qid': 'fixture', 'case_table': 'cases', 'rows': [], 'allow_empty': True, 'reviewed_keys': [{
            'table': 'cases', 'columns': ['region', 'sequence'], 'sql': 'SELECT region, sequence, id FROM cases',
        }],
    }]}))
    result = evaluate(database, manifest, {})
    assert result['queries'][0]['status'] == 'not_run'


def test_unverified_bounds_keep_known_matches_and_exclude_wrong_rows():
    """PURPOSE: Bound partial replay evidence without dropping confirmed credit or recycling Gold capacity.
    INPUT: One proven clock, one projected transformation, one disproven clock. OUTPUT: Distinct F1/Exact bounds.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY);
            CREATE TABLE observations(id INTEGER PRIMARY KEY, case_id TEXT REFERENCES cases(id), stamp TEXT, planned TEXT);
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
        wrong_compound = grade(compound)
        assert wrong_compound['extraction_exact'] == 'confirmed_non_exact'
        assert wrong_compound['extraction']['true_positive'] == 0
        assert wrong_compound['extraction_upper']['true_positive'] == 0
        mixed = grade(wrong + ' WHERE id = 1 UNION ALL ' + sql + ' WHERE id = 2')
        assert mixed['extraction_exact'] == 'unresolved'
        assert mixed['extraction']['true_positive'] == 0
        assert mixed['replays'][0]['case_lineage_conflict']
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


def test_direct_case_clock_lineage_through_ctes_and_derived_tables():
    """PURPOSE: Require projection evidence even when an unrelated identity or clock has an equal value.
    INPUT: Named CTEs, aliased joins and saved Direct rows. OUTPUT: Verified and contradicted receipts.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE tickets(id INTEGER PRIMARY KEY, public_number TEXT UNIQUE);
            CREATE TABLE assets(id INTEGER PRIMARY KEY);
            CREATE TABLE observations(id INTEGER PRIMARY KEY, ticket INTEGER REFERENCES tickets(id),
                asset INTEGER REFERENCES assets(id), stamp TEXT, scheduled TEXT);
            INSERT INTO tickets VALUES (10, 'T10');
            INSERT INTO assets VALUES (10);
            INSERT INTO observations VALUES (1,10,10,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z');
        """)
        gold_sql = """SELECT ticket AS case_id, 'Observed' AS activity, stamp AS timestamp,
            'observations' AS source_table, id AS source_record_id, 'stamp' AS source_timestamp_column
            FROM observations"""
        gold = projection_rows(db, gold_sql)
        ref = {'case_table': 'tickets', 'sql': gold_sql}
        evaluator = OccurrenceNormalizer(db, 'UTC', alternate_keys=[('tickets', ('public_number',))])
        template = """WITH stored(k, label, instant) AS (
            SELECT {case}, 'Observed', {clock}
            FROM observations o JOIN tickets t ON t.id=o.ticket JOIN assets a ON a.id=o.asset
            WHERE o.stamp IS NOT NULL
        )
        SELECT k AS case_id, label AS activity, instant AS timestamp FROM (SELECT * FROM stored)"""
        def grade(case, clock='o.stamp'):
            """PURPOSE: Compare original triple outputs. INPUT: Case and clock projections. OUTPUT: Physical result."""
            sql = template.format(case=case, clock=clock)
            result = score_log({'status': 'accepted', 'source_format': 'direct_triples', 'sql': sql,
                                'case': {'table': 'tickets'},
                                'rows': projection_rows(db, sql, triples=True, strict_triples=True)},
                               evaluator, ref, gold)
            return result['extraction_exact']
        assert grade('t.id') == 'confirmed_exact'
        assert grade('t.public_number') == 'confirmed_exact'
        assert grade('a.id') == 'confirmed_non_exact'
        assert grade('CAST(a.id AS INTEGER)') == 'unresolved'
        assert grade('t.id', 'o.scheduled') == 'confirmed_non_exact'
        assert grade('t.id', "CASE WHEN o.stamp='2026-01-01T00:00:00Z' THEN o.scheduled ELSE o.stamp END") == 'unresolved'


def test_direct_probe_never_promotes_a_previously_excluded_tied_occurrence():
    """PURPOSE: Guard against real row-selection changes under a timestamp perturbation.
    INPUT: Two physical records with identical triples and a filter/limit that selects the wrong original row.
    OUTPUT: Zero proven matches despite the same raw triples as Gold.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id INTEGER PRIMARY KEY);
            CREATE TABLE observations(id INTEGER PRIMARY KEY, case_id INTEGER REFERENCES cases(id), stamp TEXT);
            INSERT INTO cases VALUES (7);
            INSERT INTO observations VALUES
                (1,7,'2026-01-01T00:00:00Z'), (2,7,'2026-01-01T00:00:00Z');
        """)
        base = "SELECT case_id, 'Observed' AS activity, stamp AS timestamp"
        gold_sql = base + """, 'observations' AS source_table, id AS source_record_id,
            'stamp' AS source_timestamp_column FROM observations WHERE id=1"""
        sql = base + """ FROM observations
            WHERE id=2 OR stamp<>'2026-01-01T00:00:00Z' ORDER BY id LIMIT 1"""
        gold = projection_rows(db, gold_sql)
        result = score_log({'status': 'accepted', 'source_format': 'direct_triples', 'sql': sql,
                            'rows': projection_rows(db, sql, triples=True, strict_triples=True)},
                           OccurrenceNormalizer(db, 'UTC'), {'case_table': 'cases', 'sql': gold_sql}, gold)
        assert result['extraction_exact'] == 'unresolved'
        assert result['extraction']['true_positive'] == 0
        assert result['replays'][0]['clock_probe_row_selection_unverified']


def test_clock_replay_keeps_scalar_proof_when_a_split_clock_is_also_projected():
    """PURPOSE: Use one clock decoder for source verification and SQL replay.
    INPUT: Same Case with scalar and fractional split-clock occurrences. OUTPUT: Scalar TP and separate split uncertainty.
    """
    from nl2eventlog.evaluation.occurrences import clock_locator
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY);
            CREATE TABLE observations(id INTEGER PRIMARY KEY, case_id TEXT, stamp TEXT, day INTEGER, elapsed REAL);
            INSERT INTO cases VALUES ('C');
            INSERT INTO observations VALUES (1,'C','2026-01-01T00:00:01.123456789Z',NULL,NULL);
            INSERT INTO observations VALUES (2,'C',NULL,20260101,1.25);
        """)
        sql = """SELECT case_id, 'Observed' AS activity, stamp AS timestamp,
                        'observations' AS source_table, id AS source_record_id,
                        'stamp' AS source_timestamp_column,
                        NULL AS timestamp_day_column, NULL AS timestamp_clock_column
                 FROM observations WHERE stamp IS NOT NULL
                 UNION ALL
                 SELECT case_id, 'Observed', json_array(day,elapsed), 'observations', id,
                        NULL, 'day', 'elapsed'
                 FROM observations WHERE elapsed IS NOT NULL"""
        rows = projection_rows(db, sql)
        _, unit, _ = clock_locator(rows[1])
        evaluator = OccurrenceNormalizer(db, 'UTC', clock_specs={
            ('observations', unit): {'encoding': 'seconds_since_midnight'},
        })
        score = score_log({'status': 'accepted', 'sql': sql, 'rows': rows, 'case': {'table': 'cases'}},
                          evaluator, {'case_table': 'cases', 'sql': sql}, rows)
    assert score['extraction']['true_positive'] == 1
    assert score['extraction_upper']['true_positive'] == 2
    assert not any(replay.get('projection_disagrees') for replay in score['replays'])


def test_raw_sql_replay_does_not_accept_substituted_timestamp_spelling():
    """PURPOSE: Separate instant equality from reproduction of the saved SQL projection.
    INPUT: Equivalent formatted instants with one substituted in the saved Method row. OUTPUT: Replay contradiction.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY);
            CREATE TABLE observations(id INTEGER PRIMARY KEY, case_id TEXT, stamp TEXT);
            INSERT INTO cases VALUES ('C');
            INSERT INTO observations VALUES (1,'C','2026-01-01T00:00:00.123456789Z');
        """)
        sql = """SELECT case_id, 'Observed' AS activity, stamp AS timestamp,
                        'observations' AS source_table, id AS source_record_id,
                        'stamp' AS source_timestamp_column FROM observations"""
        gold = projection_rows(db, sql)
        replaced = {**gold[0], 'timestamp': '2026-01-01T09:00:00.123456789+09:00'}
        evaluator = OccurrenceNormalizer(db, 'UTC')
        assert evaluator.projected_timestamp(replaced) == evaluator.projected_timestamp(gold[0])
        score = score_log({'status': 'accepted', 'sql': sql, 'rows': [replaced], 'case': {'table': 'cases'}},
                          evaluator, {'case_table': 'cases', 'sql': sql}, gold)
    assert score['replays'][0]['projection_disagrees']
    assert score['extraction_upper']['true_positive'] == 0


def test_direct_and_source_aware_clocks_use_the_same_registered_convention():
    """PURPOSE: Apply the registered source encoding and exact precision to all prediction formats.
    INPUT: Numeric epoch and offset text fixtures. OUTPUT: Equal comparison keys for proven equivalent clocks.
    """
    from nl2eventlog.evaluation.occurrences import clock_value

    instant = '2026-01-01T00:00:00.000000001Z'
    offset = '2026-01-01T01:00:00.500000001+01:00:00.5'
    assert clock_value(instant, 'UTC') == clock_value(offset, 'UTC')
    assert clock_value('2026-01-01', 'UTC') != clock_value('2026-01-01T00:00:00Z', 'UTC')
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('CREATE TABLE observations(id INTEGER PRIMARY KEY, stamp INTEGER)')
        evaluator = OccurrenceNormalizer(db, 'UTC', clock_specs={
            ('observations', 'stamp'): {'encoding': 'epoch_ns'},
        })
        value = 1767225600000000001
        sql = "SELECT id AS case_id,'Observed' AS activity,stamp AS timestamp FROM observations"
        aware = {'source_table': 'observations', 'source_timestamp_column': 'stamp', 'timestamp': value}
        assert evaluator.direct_timestamp(value, sql) == evaluator.projected_timestamp(aware)
        assert evaluator.projected_timestamp(aware) == clock_value(instant, 'UTC')

def test_lossless_compiler_key_is_verified_against_registered_sqlite_storage():
    """PURPOSE: Reopen extended compiler keys without changing type or value.
    INPUT: Adjacent REALs and a BLOB selected by the source locator.
    OUTPUT: Only the exactly named source record is witnessed.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY);
            CREATE TABLE observations(id PRIMARY KEY, case_id TEXT, stamp TEXT);
            INSERT INTO cases VALUES ('C');
        """)
        values = [1.0, math.nextafter(1.0, math.inf), b'1']
        db.executemany("INSERT INTO observations VALUES (?,'C','2026-01-01T00:00:00Z')",
                       [(value,) for value in values])
        evaluator = OccurrenceNormalizer(db, 'UTC')
        keys = [{'sqlite_real': [2**52, -52]}, {'sqlite_real': [2**52 + 1, -52]}, {'sqlite_blob': '31'}]
        for value, encoded in zip(values, keys, strict=True):
            row = {'case_id': 'C', 'activity': 'Observed', 'timestamp': '2026-01-01T00:00:00Z',
                   'source_table': 'observations', 'source_timestamp_column': 'stamp',
                   'source_record_id': json.dumps([encoded]),
                   'source_occurrence_id': json.dumps(['observations', [encoded], 'row:stamp'])}
            event, _ = evaluator.event(row, {'table': 'cases'}, 'cases',
                                       source_key_encoding='sqlite_scalar')
            assert event.source.record[0][1] == value
            assert type(event.source.record[0][1]) is type(value)
