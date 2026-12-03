"""Check that rejected attribution candidates cannot mask recoverable knowledge."""

from types import SimpleNamespace

from nl2eventlog.evaluation.components import ComponentScorer


def test_recoverability_excludes_extra_pairs_but_pi_keeps_selected_paths(monkeypatch):
    """PURPOSE: Preserve the path-subset semantics of recoverability.
    INPUT: A correct path and one additional same-role path with a wrong assignment.
    OUTPUT: Recoverable EEG and incorrect PI when both paths are explicitly selected.
    """
    scorer = ComponentScorer.__new__(ComponentScorer)
    scorer.paths_by_pair = {('event', 'case'): ('correct', 'wrong')}
    monkeypatch.setattr(scorer, 'event_match', lambda *_: True)
    matched = frozenset({(('record',), ('right_case',))})
    wrong = frozenset({(('record',), ('wrong_case',))})
    monkeypatch.setattr(scorer, 'compatible_path', lambda path, *_: {'correct': matched, 'wrong': wrong}[path])
    rule = SimpleNamespace(event='activity', pairs=matched)
    assert scorer.covers_rule(None, rule, 'case', ['event']) == {'event'}
    assert scorer.covers_rule(None, rule, 'case', ['event'], {'event': ['correct']}) == {'event'}
    assert scorer.covers_rule(None, rule, 'case', ['event'], {'event': ['correct', 'wrong']}) == set()


def test_registered_optional_ed_can_be_unobserved_only_in_the_structural_scope(monkeypatch):
    """PURPOSE: Use the bound Case population for an approved optional ED.
    INPUT: ED with occurrences outside the scope and a witnessed empty in-scope assignment.
    OUTPUT: Optional only with a valid scope and an empty, verified path.
    """
    from nl2eventlog.evaluation.airlineflow_references import ReferenceRoleScope

    scorer = ComponentScorer.__new__(ComponentScorer)
    scorer.references = {'fixture': SimpleNamespace(scope=ReferenceRoleScope('assigned', 'transfers', ('assigned',)))}
    scorer.catalog = SimpleNamespace(queries={'fixture': {'optional_unobserved_events': [
        {'activity': 'Action', 'table': 'observations', 'key': ['id'], 'clock': 't',
         'carrier': 'phase', 'value': 'optional', 'role': 'assigned'}]}}, footprint=lambda _: {('outside',)})
    scorer.events = {'ed': {'source_table': 'observations', 'source_row_key': ['id'],
                            'timestamp_columns': ['t'], 'activity_label': 'Action',
                            'row_selection': {'kind': 'equals', 'column': 'phase', 'value': 'optional'}}}
    monkeypatch.setattr(scorer, 'activity', lambda _: 'Action')
    monkeypatch.setattr(scorer, 'pi_source', lambda _, expected: expected)
    monkeypatch.setattr(scorer, 'scope_correct', lambda pi, _: pi['case_scope'] == 'assigned')
    monkeypatch.setattr(scorer, 'compatible_path', lambda path, *_: {'empty': frozenset(), 'unknown': None}[path])
    prediction = {'case_scope': 'assigned', 'case_notion_et_id': 'case',
                  'verified_attribution_paths': {'ed': ['empty']}}
    assert scorer.optional_events('fixture', {'ed'}, prediction) == {'ed'}
    assert not scorer.optional_events('fixture', {'ed'}, {**prediction, 'case_scope': None})
    assert not scorer.optional_events('fixture', {'ed'}, {**prediction, 'verified_attribution_paths': {'ed': ['unknown']}})


def test_pi_facets_use_typed_subsets_optional_and_independent_adjudication():
    """PURPOSE: Grade complete, incomplete and evidence-pending PI independently of SQL execution.
    INPUT: Authored ticket rules plus narrower EDs and one approved empty event. OUTPUT: Five conjunctive facets.
    """
    from contextlib import closing
    import sqlite3
    from nl2eventlog.evaluation.airlineflow_references import EventReference, RequestReference, RuleReference

    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE tickets(id TEXT PRIMARY KEY);
            CREATE TABLE records(id INTEGER PRIMARY KEY, ticket_id TEXT, stamp TEXT, reason);
            INSERT INTO tickets VALUES ('C');
            INSERT INTO records VALUES (1,'C','2026-01-01',1),(2,'C','2026-01-01','1');
        """)
        expected = EventReference('Observed', 'records', ('id',), 'stamp', None, None)
        pairs = frozenset({((1,), ('C',)), ((2,), ('C',))})
        reference = RequestReference('Ticket', 'tickets', ('id',), frozenset({('C',)}), None, ('Observed',),
                                     (RuleReference(expected, 'none', pairs),))
        reviews = [{'gold': 'Observed', 'predicted': 'Numeric observation', 'source_table': 'records',
                    'clock': 'stamp', 'carrier_column': 'reason', 'carrier_value': 1, 'verdict': 'equivalent'}]
        optional = {'activity': 'Observed', 'table': 'records', 'key': ['id'], 'clock': 'stamp',
                    'carrier': 'reason', 'value': 'optional'}
        catalog = SimpleNamespace(queries={'fixture': {'pi_activity_reviews': reviews,
                                 'optional_unobserved_events': [optional]}}, request=lambda _: reference,
                                 aliases=lambda _: {}, footprint=lambda event: event.footprint(db))
        entity = {'id': 'case', 'anchor_table': 'tickets', 'name': 'Ticket', 'instance_granularity': 'ticket',
                  'population': {'maps': [{'table': 'tickets', 'key_columns': ['id'],
                                          'validation': {'executed': True, 'status': 'pass'}}]}}
        definitions, paths = [], []
        for identifier, label, value, predicate in (
            ('integer', 'Numeric observation', 1, "typeof(reason)='integer'"),
            ('text', 'Observed', '1', "typeof(reason)='text'"),
            ('pending', 'Other process expression', 1, "typeof(reason)='integer'"),
            ('optional', 'Observed', 'optional', "reason='optional'"),
        ):
            definitions.append({'id': identifier, 'source_table': 'records', 'source_row_key': ['id'],
                'timestamp_columns': ['stamp'], 'activity_label': label,
                'row_selection': {'kind': 'equals', 'column': 'reason', 'value': value}})
            paths.append({'id': identifier, 'event_definition_id': identifier, 'to': 'case',
                'validation_status': 'valid', 'from_table': 'records',
                'case_map': {'source_event_key_columns': ['id'], 'case_key_fields': ['id'],
                    'map_sql': 'SELECT json_array(id) AS source_event_id, json_array(ticket_id) AS case_id '
                               'FROM records WHERE ' + predicate}})
        scorer = ComponentScorer(db, catalog, {'entity_types': [entity], 'event_definitions': definitions,
                                               'attribution_paths': paths})
        selected = {'case_notion_et_id': 'case', 'selected_event_definition_ids': ['integer', 'text', 'optional'],
                    'verified_attribution_paths': {'integer': ['integer'], 'text': ['text'], 'optional': ['optional']}}
        correct = scorer.pi('fixture', selected)
        assert correct['exact'] and len(correct['elements']) == 5
        assert correct['recoverability']
        axes = scorer.eeg()
        assert axes['event_definitions']['coverage'] == {'matched': 1, 'denominator': 1, 'value': 1.0}
        assert axes['event_definitions']['element_verdicts'] == {'integer': True, 'text': True}
        assert axes['attribution']['coverage']['matched'] == 1
        assert axes['attribution']['element_verdicts'] == {'integer': True, 'text': True}
        partial = ComponentScorer(db, catalog, {
            'entity_types': [entity], 'event_definitions': definitions[:1], 'attribution_paths': paths[:1]})
        partial_ed = partial.eeg()['event_definitions']
        assert partial_ed['coverage']['matched'] == 0
        assert partial_ed['correctness']['matched'] == 1

        # Explicit semantic distinction overrides a broad label recognized by the alias policy.
        reviews.append({'gold': 'Observed', 'predicted': 'Observed', 'source_table': 'records',
                        'clock': 'stamp', 'carrier_column': 'reason', 'carrier_value': '1',
                        'verdict': 'non_equivalent'})
        rejected = scorer.pi('fixture', selected)
        assert rejected['elements']['activity_selection'] is False
        assert rejected['elements']['event_definition_selection'] is False
        reviews.pop()

        # A valid binding whose projection could not be replayed is unverified.
        paths[0]['case_map']['map_sql'] = (
            'SELECT json_array(id) as source_event_id, json_array(ticket_id) as case_id FROM unavailable_records')
        scorer.path_pairs.cache_clear()
        pending_path = scorer.pi('fixture', selected)
        assert pending_path['status'] == 'unverified'
        assert pending_path['elements']['attribution_and_role'] is None
        assert 'integer' not in scorer.eeg()['attribution']['element_verdicts']
        paths[0]['case_map']['map_sql'] = (
            "SELECT json_array(id) as source_event_id, json_array(ticket_id) as case_id "
            "FROM records WHERE typeof(reason)='integer'")
        scorer.path_pairs.cache_clear()
        scorer.path_replay_failures.clear()
        assert scorer.pi('fixture', {**selected, 'case_scope': {'kind': 'bogus'}})['elements']['case_scope'] is False
        assert scorer.pi('fixture', {**selected, 'case_notion_et_id': 'other'})['elements']['case_notion'] is False
        assert scorer.pi('fixture', {**selected, 'verified_attribution_paths': {'integer': ['text']}})['elements'][
            'attribution_and_role'] is False
        pending = scorer.pi('fixture', {**selected, 'selected_event_definition_ids': ['pending', 'text'],
                          'verified_attribution_paths': {'pending': ['pending'], 'text': ['text']}})
        assert pending['status'] == 'unverified' and pending['elements']['activity_selection'] is None
        incorrect = scorer.pi('fixture', {**selected, 'selected_event_definition_ids': ['text', 'missing'],
                              'verified_attribution_paths': {'text': ['text']}})
        assert incorrect['elements']['event_definition_selection'] is False
        assert incorrect['exact'] is False


def test_structural_scope_includes_unobserved_cases_and_requires_the_bound_reference():
    """PURPOSE: Reproduce the observed-label error with unrelated ETs and role references.
    INPUT: Independent vehicle fixture with 4 Cases, role populations of 2 Cases and 1 event.
    OUTPUT: Same event-bearing Cases under several scopes, with only the authored scope correct.
    """
    import sqlite3
    from contextlib import closing
    from nl2eventlog.evaluation.airlineflow_references import (
        ReferenceRoleScope, RequestReference, authored_case_scope,
    )

    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE vehicles(id TEXT PRIMARY KEY);
            CREATE TABLE transfers(id TEXT PRIMARY KEY,
                assigned TEXT UNIQUE REFERENCES vehicles(id),
                previous TEXT UNIQUE REFERENCES vehicles(id));
            CREATE TABLE records(id TEXT PRIMARY KEY, vehicle TEXT REFERENCES vehicles(id));
            INSERT INTO vehicles VALUES ('seen'), ('assigned_silent'), ('previous_silent'), ('unassigned');
            INSERT INTO transfers VALUES ('one','seen','seen'), ('two','assigned_silent','previous_silent');
            INSERT INTO records VALUES ('one','seen');
        """)
        constraint = ReferenceRoleScope('assigned', 'transfers', ('assigned',))
        rules = [{'role': 'assigned', 'scope_outbound': True, 'case_key': 'id'},
                 {'role': 'assigned', 'scope_outbound': False, 'case_key': 'assigned',
                  'path': [('transfer_id', 'transfers', 'id')]}]
        direct = {'role': 'assigned', 'scope_outbound': False, 'case_key': 'assigned',
                  'source_table': 'transfers', 'path': []}
        scope = authored_case_scope([*rules, direct], constraint)
        assert scope == constraint
        assert authored_case_scope([rules[1]], constraint) is None
        reference = RequestReference('Vehicle', 'vehicles', ('id',),
                                     frozenset({('seen',), ('assigned_silent',)}), scope, (), ())
        scorer = ComponentScorer.__new__(ComponentScorer)
        scorer.db = db
        step = {'left_table': 'vehicles', 'left_columns': ['id'], 'right_table': 'transfers',
                'right_columns': ['assigned'], 'direction': 'parent_to_child', 'declared': True,
                'child_key_unique': True}
        scope_record = {'kind': 'reference_role', 'role': 'Assigned Vehicle', 'step': step}
        assert scorer.scope_correct({'case_scope': scope_record}, reference)
        assert not scorer.scope_correct({'case_scope': None}, reference)
        assert not scorer.scope_correct({'case_scope': {**scope_record, 'role': 'previous',
            'step': {**step, 'right_columns': ['previous']}}}, reference)
        assert not scorer.scope_correct({'case_scope': {
            **scope_record, 'step': {**step, 'direction': 'child_to_parent'}}}, reference)
        for join in ('', 'JOIN transfers t ON t.assigned = r.vehicle',
                     'JOIN transfers t ON t.previous = r.vehicle'):
            assert db.execute(f'SELECT r.vehicle FROM records r {join}').fetchall() == [('seen',)]

        # A coincidentally equal full population does not normalize away the explicit restriction.
        db.execute("INSERT INTO transfers VALUES ('three','previous_silent','assigned_silent'), "
                   "('four','unassigned','unassigned')")
        from dataclasses import replace
        all_cases = frozenset(db.execute('SELECT id FROM vehicles'))
        assert scorer.scope_correct({'case_scope': scope_record}, replace(reference, population=all_cases))
        assert not scorer.scope_correct({'case_scope': None}, replace(reference, population=all_cases))
        assert scorer.scope_correct({'case_scope': None}, replace(reference, population=all_cases, scope=None))


def test_component_coverage_unions_typed_ed_and_path_subsets(monkeypatch):
    """PURPOSE: Require all compatible ED/path subsets and ignore unrelated alternatives.
    INPUT: Two refined EDs over three assignments. OUTPUT: Full coverage only for a complete valid union.
    """
    scorer = ComponentScorer.__new__(ComponentScorer)
    left, middle, right = (((str(n),), ('case',)) for n in range(3))
    rule = SimpleNamespace(event='required', pairs=frozenset({left, middle, right}))
    scorer.paths_by_pair = {('first', 'case'): ('a', 'b', 'wrong'), ('second', 'case'): ('c',)}
    monkeypatch.setattr(scorer, 'pi_event', lambda *_: True)
    assignments = {'a': {left}, 'b': {middle}, 'c': {right}, 'wrong': {(('extra',), ('case',))}}
    monkeypatch.setattr(scorer, 'compatible_path', lambda path, *_: assignments[path])
    assert scorer.covers_rule(None, rule, 'case', ['first', 'second'], qid='fixture') == {'first', 'second'}
    assert not scorer.covers_rule(None, rule, 'case', ['first'], qid='fixture')
    assert not scorer.covers_rule(None, rule, 'case', ['first', 'second'],
                                  {'first': ['a', 'b', 'wrong'], 'second': ['c']}, qid='fixture')


def test_typed_carrier_keys_do_not_merge_numeric_footprints():
    """PURPOSE: Preserve type-sensitive ED caching and attribution even when carrier values compare equal in Python.
    INPUT: Integer and real carrier values 1 and 1.0. OUTPUT: Distinct reference and footprint cache entries.
    """
    import sqlite3
    from contextlib import closing
    from functools import lru_cache
    from nl2eventlog.evaluation.airlineflow_references import EventReference

    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE observations(id INTEGER PRIMARY KEY, t TEXT, carrier);
            INSERT INTO observations VALUES (1,'2026-01-01',1),(2,'2026-01-01',1.0);
        """)
        footprint = lru_cache(maxsize=None)(lambda event: event.footprint(db))
        integer = EventReference('Act', 'observations', ('id',), 't', 'carrier', 1)
        real = EventReference('Act', 'observations', ('id',), 't', 'carrier', 1.0)
        assert footprint(integer) == {(1,)}
        assert footprint(real) == {(2,)}


def test_assessed_correctness_includes_known_attribute_errors_only():
    """PURPOSE: Keep independently known semantic errors in the assessed denominator.
    INPUT: Event code, coincident location proxy, and unmatched unknown ED. OUTPUT: One correct, one false, one pending.
    """
    import sqlite3
    from contextlib import closing
    from nl2eventlog.evaluation.airlineflow_references import EventReference, RequestReference, RuleReference

    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT PRIMARY KEY);
            CREATE TABLE records(id TEXT PRIMARY KEY, t TEXT, action TEXT, station TEXT, unknown TEXT);
            INSERT INTO cases VALUES ('a');
            INSERT INTO records VALUES ('1','2026-01-01','observed','gate','u');
        """)
        expected = EventReference('Observed', 'records', ('id',), 't', 'action', 'observed')
        reference = RequestReference('Ticket', 'cases', ('id',), frozenset({('a',)}), None, ('Observed',),
                                     (RuleReference(expected, 'none', frozenset({(('1',), ('a',))})),))
        catalog = SimpleNamespace(queries={'fixture': {}}, request=lambda _: reference, aliases=lambda _: {},
                                  footprint=lambda event: event.footprint(db))
        events = [{'id': field, 'source_table': 'records', 'source_row_key': ['id'],
                   'ts_id': f'unrelated:{field}', 'occurrence_time_source': {'columns': ['t']},
                   'alpha': {'kind': 'value', 'column': field, 'value': value},
                   'activity_label': name}
                  for field, value, name in (('action', 'observed', 'Observed'), ('station', 'gate', 'Gate'),
                                              ('unknown', 'u', 'Unknown action'))]
        scorer = ComponentScorer(db, catalog, {'event_definitions': events},
                                 reviewed_attribute_fields=[('records', 'station')])
        axis = scorer.eeg()['event_definitions']
        assert axis['correctness'] == {'matched': 1, 'denominator': 2, 'value': 0.5}
        assert axis['unreviewed'] == 1
        assert axis['coverage']['matched'] == 1
        assert scorer.pi_source('station', expected) is None
        assert scorer.pi_source('unknown', expected) is None


def test_attribution_does_not_coerce_sqlite_integer_keys_to_real():
    """PURPOSE: Reject attribution assigned to a different typed coordinate with the same numeric value.
    INPUT: An integer source/Case and alternate projections casting either key to REAL.
    OUTPUT: Only the projection preserving both key storage classes satisfies the reference.
    """
    import sqlite3
    from contextlib import closing
    from nl2eventlog.evaluation.airlineflow_references import EventReference, RequestReference, RuleReference

    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE tickets(id INTEGER PRIMARY KEY);
            CREATE TABLE observations(id INTEGER PRIMARY KEY, ticket_id INTEGER, stamp TEXT);
            INSERT INTO tickets VALUES (1);
            INSERT INTO observations VALUES (2,1,'2026-01-01');
        """)
        event = EventReference('Observed', 'observations', ('id',), 'stamp', None, None)
        rule = RuleReference(event, 'none', frozenset({((2,), (1,))}))
        reference = RequestReference('Ticket', 'tickets', ('id',), frozenset({(1,)}), None, ('Observed',), (rule,))
        catalog = SimpleNamespace(queries={'fixture': {}}, request=lambda _: reference, aliases=lambda _: {},
                                  footprint=lambda e: e.footprint(db))
        entity = {'id': 'case', 'anchor_table': 'tickets', 'name': 'Ticket', 'instance_granularity': 'ticket',
                  'population': {'maps': [{'table': 'tickets', 'key_columns': ['id'],
                                           'validation': {'executed': True, 'status': 'pass'}}]}}
        definition = {'id': 'event', 'source_table': 'observations', 'source_row_key': ['id'],
                      'timestamp_columns': ['stamp'], 'activity_label': 'Observed'}
        projections = {'native': ('id', 'ticket_id'), 'wrong_source': ('CAST(id AS REAL)', 'ticket_id'),
                       'wrong_case': ('id', 'CAST(ticket_id AS REAL)')}
        paths = []
        for identifier, (source, target) in projections.items():
            paths.append({'id': identifier, 'event_definition_id': 'event', 'to': 'case',
                          'validation_status': 'valid', 'from_table': 'observations',
                          'case_map': {'source_event_key_columns': ['id'], 'case_key_fields': ['id'],
                                       'map_sql': f'SELECT json_array({source}) AS source_event_id, '
                                                  f'json_array({target}) AS case_id FROM observations'}})
        scorer = ComponentScorer(db, catalog, {'entity_types': [entity], 'event_definitions': [definition],
                                               'attribution_paths': paths})
        assert scorer.compatible_path('native', 'event', 'case', reference, rule) == rule.pairs
        assert scorer.compatible_path('wrong_source', 'event', 'case', reference, rule) is None
        assert scorer.compatible_path('wrong_case', 'event', 'case', reference, rule) is None
