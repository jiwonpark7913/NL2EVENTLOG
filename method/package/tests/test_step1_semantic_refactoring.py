"""Independent, offline controls for scope and physical/semantic judgment authority."""

from contextlib import closing
import json
import sqlite3
from types import SimpleNamespace

import pytest

from examples.run import ExampleClient
from nl2eventlog.common.artifacts import write
from nl2eventlog.step1_understand.eeg_configuration import DbuConfig
from nl2eventlog.step1_understand.pipeline import build_evidence_graph
from nl2eventlog.step1_understand.semantic_decisions import decision_record, review_trigger, semantic_status


class ScopedEventClient(ExampleClient):
    """Return an explicit scoped business claim through the ordinary application endpoint."""

    def __init__(self, scenario):
        """PURPOSE: Choose a scripted control variant. INPUT: Test variant. OUTPUT: Local client."""
        super().__init__()
        self.scenario = scenario
        self.event_requests = []

    def create(self, **kwargs):
        """PURPOSE: Test application wire validation without an API. INPUT: Existing role request. OUTPUT: Scripted response."""
        role = kwargs['response_format']['json_schema']['name']
        if role != 'column_activity_semantics':
            return super().create(**kwargs)
        body = kwargs['messages'][-1]['content'].split('\n', 1)[1].rsplit('\n', 1)[0]
        payload = json.loads(body)
        self.event_requests.append(payload)
        stated = next((e for e in payload['evidence'] if e['id'].startswith('C:entry.stamp:')), None)
        if not stated:
            decision = dict(status='unresolved', occurrence='uncertain', activity_name=None, time_role='unknown',
                            citations=[], reason='No source establishes an occurrence.')
        else:
            reference = 'not_offered' if self.scenario == 'foreign' else stated['id']
            conflict = self.scenario == 'conflict'
            decision = dict(status='conflicting' if conflict else 'supported', occurrence='supported',
                            activity_name='Custody passed', time_role='business_occurrence',
                            citations=[dict(evidence_id=reference, quote=stated['text'])],
                            reason='The selector identifies the recorded moment when custody changed.')
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(decision),
            refusal=None), finish_reason='stop')], usage=None)


@pytest.mark.parametrize(('scenario','definition','rows','expected'), [
    ('valid', 'This value denotes the instant of the passage of custody.', ['2024-06-01 09:00:00'], 'executable'),
    ('valid', 'Each instant corresponds to the passage of custody across the boundary.', ['2024-06-01 09:00:00'], 'executable'),
    ('foreign', 'This value denotes the instant of the passage of custody.', ['2024-06-01 09:00:00'], 'unresolved'),
    ('conflict', 'This value denotes the instant of the passage of custody.', ['2024-06-01 09:00:00'], 'unresolved'),
    ('empty', '', [], 'unresolved'),
    ('unrecognized', 'This value denotes the instant of the passage of custody.', ['1 mars 2024 09:00:00'], 'executable'),
    ('mixed', 'This value denotes the instant of the passage of custody.',
     ['2024-06-01 09:00:00', '1 mars 2024 09:00:00'], 'executable'),
    ('scheduled', 'Planned time for the passage of custody.', ['2024-06-01 09:00:00'], 'unresolved'),
])
def test_semantic_evidence_cannot_waive_physical_or_scope_validation(tmp_path, scenario, definition, rows, expected):
    """PURPOSE: Follow unknown clocks through the production pipeline with rigorously paired controls.
    INPUT: Independent typed table, DD claims and mixed supported or unrecognized formats. OUTPUT: Distinct proof/status.
    """
    database, dd = tmp_path/'sample.sqlite', tmp_path/'dictionary.json'
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute('CREATE TABLE entry (id INTEGER PRIMARY KEY, stamp TIMESTAMP)')
        connection.executemany('INSERT INTO entry(stamp) VALUES (?)', [(v,) for v in rows])
    write(dd, {'entry': {'description': 'One established transfer record.',
                         'columns': {'id': {'description': 'Transfer record number.'},
                                     'stamp': {'description': definition}}}})
    config = DbuConfig(repair=False, global_ot_review=False, pairwise_identity_llm=False)
    client = ScopedEventClient(scenario)
    result = build_evidence_graph(database, dd, config, client)
    clock = next(t for t in result.data['timestamps'] if t['columns'] == ['stamp'])
    event = next(b for b in result.data['bindings'] if b['ts_id'] == clock['ts_id'])
    assert event['extraction_status'] == expected
    if expected == 'executable':
        assert len(client.event_requests) == 1
        assert event['semantic_signature']['method'] == 'reused_occurrence_review'
        assert event['validation_axes']['physical_validity'] == 'valid'
    if scenario in {'unrecognized', 'mixed'}:
        assert clock['parse_ratio'] < 1
        assert event['validation_axes']['rule_executable']['status'] == 'pass'
    if scenario in {'empty', 'scheduled'}:
        assert event['validation_axes']['physical_validity'] == 'valid'
        assert event['extraction_checks']['time'] != 'supported'


def test_judgment_scope_and_review_disposition():
    """PURPOSE: Preserve separate conclusions for the same candidate in different scopes.
    INPUT: Two scoped evidence records and native status sets. OUTPUT: Stable separation and review triggers.
    """
    a = decision_record('ed', 'clock', 'occurrence', ['span'], {'value': 2}, status='supported', reason='evidence')
    b = decision_record('ed', 'clock', 'recorded', ['other'], {'value': '2'}, status='unsupported', reason='evidence')
    assert a['id'] != b['id']
    assert review_trigger(a) is None
    assert review_trigger(b) is None
    assert review_trigger({**a, 'status': 'conflict'}) == 'conflicting_evidence'
    assert review_trigger({**a, 'status': 'unknown', 'review_attempted': True}) is None
    assert semantic_status(['invalid', 'unknown']) == 'unknown'


def test_attribution_scope_without_revisiting_settled_paths(tmp_path):
    """PURPOSE: Leave existing documented roles as context, and keep a valid physical path even when a role fails.
    INPUT: Three verified paths and a partial scripted review. OUTPUT: Exact focus, cited incompatible role, retained paths.
    """
    from nl2eventlog.common.event_definition_eligibility import review_entity_events
    database = tmp_path/'paths.sqlite'
    with closing(sqlite3.connect(database)) as connection:
        connection.execute('CREATE TABLE items (id INTEGER PRIMARY KEY)')
    fact = {'id':'C:items.at:definition','table':'items','column':'at','text':'An item is only a reference here.'}
    clock = dict(ts_id='clock', columns=['at'], semantic_role='business_occurrence', role_status='supported')
    definition = dict(id='ed', ts_id='clock', table='items', source_row_key=['id'],
                      row_selection={'kind':'all_rows'}, alpha={'kind':'column','name':'An activity'},
                      extraction_checks=dict.fromkeys(('activity','occurrence','identity','time'), 'supported'))
    step = dict(left_table='items',left_columns=['id'],right_table='target',right_columns=['id'])
    paths = [dict(id=name, to='et', event_definition_id='ed', validation_status='valid', joins=[step])
             for name in ('known','incompatible','missing')]
    paths[0]['case_role'] = {'role':'owner','dictionary_id':fact['id'],'quote':fact['text']}
    graph = dict(timestamps=[clock], bindings=[definition], attribution_paths=paths,
                 concepts=[dict(id='et',name='Target')])
    called = []

    def create(**kwargs):
        """PURPOSE: Return a single new role result. INPUT: Inventory focus. OUTPUT: One response and one omitted path."""
        payload = json.loads(kwargs['messages'][-1]['content'])
        called.append(payload['focus'])
        row = {'id':payload['focus']['paths'][0], 'status':'incompatible','role':'subject',
               'relationship_kind':'unknown','reason':'The column states this is a reference.', 'evidence':[1]}
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',
            message=SimpleNamespace(content=json.dumps(dict(reviewed=[], paths=[row], duplicates=[]))))], usage=None)

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    audits = review_entity_events(graph, {'semantic_statements':[fact]}, database, client, 'fixture')
    assert called == [{'definitions':[], 'paths':[2,3]}]
    assert audits[0]['decision_findings']['paths_missing'] == [3]
    assert paths[0]['semantic_relationship']['status'] == 'supported'
    assert paths[1]['semantic_relationship']['status'] == 'unsupported'
    assert paths[2]['semantic_relationship']['status'] == 'unknown'
    assert all(path['validation_status'] == 'valid' for path in paths)
    assert graph['entity_event_review_status']['et']['status'] == 'incomplete'


def test_review_budget_keeps_unknown_clock_in_diagnostics(tmp_path):
    """PURPOSE: Check shared-budget exhaustion is not a negative semantic verdict.
    INPUT: A public scalar clock and no late review slots. OUTPUT: No request and an unresolved ED.
    """
    from nl2eventlog.step1_understand.project_runtime_evidence_graph import to_runtime_graph

    database, dd = tmp_path/'budget.sqlite', tmp_path/'dictionary.json'
    with closing(sqlite3.connect(database)) as connection:
        connection.executescript("""
            CREATE TABLE entry(id INTEGER PRIMARY KEY, stamp TIMESTAMP);
            INSERT INTO entry VALUES(1, '2024-06-01 09:00:00');
        """)
    write(dd, {'entry': {'description': 'One established transfer record.',
                         'columns': {'id': {'description': 'Transfer record number.'},
                                     'stamp': {'description': 'The instant of the passage of custody.'}}}})
    config = DbuConfig(repair=False, global_ot_review=False, pairwise_identity_llm=False,
                       activity_semantic_review_budget=0)
    client = ScopedEventClient('valid')
    result = build_evidence_graph(database, dd, config, client)
    event, = result.data['bindings']
    assert event['extraction_status'] == 'unresolved'
    assert event['activity_semantics']['review_status'] == 'review_budget_exhausted'
    assert event['validation_axes']['physical_validity'] == 'valid'
    assert event['validation_axes']['semantic_support'] == 'unknown'
    assert not client.event_requests
    assert not any(d['extraction_status'] == 'executable' for d in to_runtime_graph(result, database)['event_definitions'])


def test_same_kind_does_not_merge_grains_or_identifiers():
    """PURPOSE: Separate matching business kinds, grains and instance domains.
    INPUT: Public descriptions and coincident physical keys. OUTPUT: Exact supported group and explicit rejected pair.
    """
    from nl2eventlog.step1_understand.identify_and_classify_entities import (
        _identity_mapping_claim, classify_entity_types,
    )

    fact = {'id': 'description', 'text': 'A specimen may be measured individually or tracked as a cohort.'}
    targets = [dict(id=name, status='supported', representation_role='primary_subject', constraint_kind='primary',
                    source={'table': name, 'columns': ['id']}, business_meaning='Specimen', instance_granularity=grain,
                    evidence=[fact], structural_validation={'unique': True}, table_definition='A specimen register.')
               for name, grain in [('single', 'one specimen'), ('alias', 'one specimen'), ('cohort', 'one cohort')]]
    calls = []

    def create(**request):
        """PURPOSE: Supply a grounded grain-only rejection. INPUT: Classification request. OUTPUT: Scripted verdict."""
        payload = json.loads(request['messages'][-1]['content'])
        calls.append(payload)
        decision = dict(left='single', right='cohort', same_business_kind='YES', same_granularity='NO',
                        evidence=['description'])
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps({'pair_decisions': [decision]})))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    groups, pairs, _, _ = classify_entity_types(targets, {'semantic_statements': [fact]}, client, 'fixture', {})
    assert {frozenset(group) for group in groups} == {frozenset(['single','alias']), frozenset(['cohort'])}
    assert calls[0]['settled_same_kind_and_grain'] == [['alias', 'single']]
    assert pairs[frozenset(['single', 'cohort'])]['status'] == 'rejected'
    relation = {'statistics': {'overlap_ratio': 1.0, 'collision_check': {'conflicts': 0}},
                'final_decision': 'UNRESOLVED', 'validation_status': 'valid'}
    assert _identity_mapping_claim(targets[0], targets[1], relation)[0] == 'uncertain'


@pytest.mark.parametrize('has_semantic_declaration', [False, True])
def test_structural_containment_requires_business_evidence(tmp_path, has_semantic_declaration):
    """PURPOSE: Keep FK and temporal containment separate from business part-of.
    INPUT: A real nested interval and optional exact structured DD declaration. OUTPUT: Physical support with scoped meaning.
    """
    from nl2eventlog.step1_understand.assess_table_reference_evidence import classify_table_references

    database = tmp_path/'nested.sqlite'
    with closing(sqlite3.connect(database)) as connection:
        connection.executescript("""
            CREATE TABLE envelopes(id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT);
            CREATE TABLE packets(id INTEGER PRIMARY KEY, envelope INTEGER REFERENCES envelopes(id),
                                 started_at TEXT, finished_at TEXT);
            INSERT INTO envelopes VALUES (1,'2025-01-01 00:00:00','2025-01-01 10:00:00');
            INSERT INTO packets VALUES (1,1,'2025-01-01 01:00:00','2025-01-01 02:00:00');
        """)
    reference = dict(id='fk', child_table='packets', parent_table='envelopes', columns=[('envelope', 'id')])
    keys = [dict(table=t, pk=['id']) for t in ('packets', 'envelopes')]
    timestamps = [dict(ts_id=f'{t}.{c}', table=t, source='column', columns=[c], detected_format='iso_datetime')
                  for t in ('packets', 'envelopes') for c in ('started_at', 'finished_at')]
    declaration = dict(relationship_kind='part_of', child='packets', parent='envelopes',
                       child_columns=['envelope'], parent_columns=['id'], description='Constituent package.')
    result, = classify_table_references([reference], {'relations': [declaration] if has_semantic_declaration else []},
        db_path=database, table_keys=keys, timestamps=timestamps, include_identity_candidates=False)
    assert result['structural_evidence']['passed']
    assert result['temporal_evidence']['status'] == 'passed'
    assert result['kind'] == ('part_of' if has_semantic_declaration else 'candidate_part_of')
