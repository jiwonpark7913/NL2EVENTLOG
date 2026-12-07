"""Exercise independent Canonical staging, scoped decisions and atomic projection."""

import json
import sqlite3
from types import SimpleNamespace

import pytest

from nl2eventlog.common.event_definition_eligibility import review_inventory
from nl2eventlog.step1_understand.carrier_event_families import apply_carrier_policy
from nl2eventlog.step1_understand.validate_event_review_patches import (
    defer_partition_conflicts, definition_conflicts,
)


def test_initial_conflict_defers_only_valid_additive_partitions():
    """PURPOSE: Keep additive bundles available to Canonical. INPUT: Native selectors.
    OUTPUT: Same-clock broad/child overlaps defer; duplicate children remain hard failures.
    """
    broad = {'id': 'whole', 'ts_id': 'clock', 'alpha': {'kind': 'column', 'name': 'Occurrence'}}
    children = [{'id': name, 'ts_id': 'clock',
                 'alpha': {'kind': 'value', 'column': 'category', 'name': name, 'value': value}}
                for name, value in [('small', 1), ('large', 2)]]
    candidates = [broad, *children]
    changed = {'small', 'large'}
    assert defer_partition_conflicts(candidates, definition_conflicts(candidates, changed), changed) == []
    assert 'pending_partition_broad_ids' not in broad
    assert all(item['pending_partition_broad_ids'] == ['whole'] for item in children)
    children[1]['alpha']['value'] = 1
    conflicts = definition_conflicts(candidates, changed)
    assert defer_partition_conflicts(candidates, conflicts, changed) == [
        {'definition_ids': ['large', 'small'], 'reason': 'overlapping_occurrence_alternatives'}]


@pytest.fixture
def partition(tmp_path):
    """PURPOSE: Build typed occurrence rows plus independent primary and optional role maps.
    INPUT: Local temporary directory. OUTPUT: SQLite source and graph before Canonical proof.
    """
    database = tmp_path / 'public.sqlite'
    with sqlite3.connect(database) as con:
        con.executescript("""
            CREATE TABLE measures(id INTEGER PRIMARY KEY, category INTEGER, mark TEXT,
                                  station INTEGER, observer INTEGER);
            INSERT INTO measures VALUES
                (11, 1, '2025-01-01 00:00:00', 1, 2),
                (12, 2, '2025-01-01 00:00:00', 1, 4),
                (13, 1, '2025-02-01 00:00:00', 3, NULL);
        """)
    definitions, paths, edges = [], [], []
    review = {'members': ['small', 'large'], 'status': 'supported', 'citations': [{'id': 'C:measures.mark'}]}
    for name, value in [('whole', None), ('small', 1), ('large', 2)]:
        broad = value is None
        selector = {'kind': 'all_rows'} if broad else {'kind': 'equals', 'column': 'category', 'value': value}
        definition = dict(id=name, activity=name, source_table='measures', source_row_key=['id'],
            source_kind='column_event' if broad else 'row_activity', occurrence_identity_status='supported',
            occurrence_time_source={'columns': ['mark']}, row_selection=selector, extraction_status='executable',
            timestamp_columns=['mark'], timestamp_candidates=[{'kind': 'direct', 'column': 'mark'}],
            semantic_signature={'interpretation_status': 'supported', 'temporal_role': 'completion',
                                'evidence_refs': ['C:measures.mark']})
        if broad:
            definition['partition_reviews'] = {'station': review}
        else:
            definition.update(raw_values=[value], activity_column='category', pending_partition_broad_ids=['whole'],
                activity_semantics={'status': 'supported', 'citations': [
                    {'evidence_id': f'C:measures.category:{value}'}]})
            edges.append(dict(id=name, binding_pair=['whole', name], relationship='alternative', status='supported'))
        definitions.append(definition)
        for role in ('station', 'observer'):
            condition = (' AND category = ?' if not broad else '')
            case_map = dict(map_sql=f'SELECT json_array(id), json_array({role}) FROM measures '
                                     f'WHERE mark IS NOT NULL AND {role} IS NOT NULL' + condition,
                            map_parameters=[] if broad else [value],
                            source_event_key_columns=['id'], case_key_fields=['id'])
            paths.append(dict(id=f'{name}-{role}', to='station', target_table_key_id='station_by_id',
                event_definition_id=name, validation_status='valid', role_scope={'role': role},
                applicability={'condition': {'kind': 'not_null', 'column': role}, 'base_path_id': name},
                joins=[], case_map=case_map))
    return database, {'event_definitions': definitions, 'attribution_paths': paths,
                      'event_definition_pair_relationships': edges}


def test_complete_partition_replaces_broad_and_preserves_both_roles(partition):
    """PURPOSE: Prove a nonempty high-fidelity replacement. INPUT: Reviewed partition with a partial role.
    OUTPUT: Both children and their four role maps publish atomically.
    """
    database, graph = partition
    final = apply_carrier_policy(graph, database)
    assert {d['id'] for d in final['event_definitions']} == {'small', 'large'}
    assert final['retired_event_definitions'][0]['id'] == 'whole'
    assert len(final['attribution_paths']) == 4
    assert final['pending_event_definitions'] == []
    assert {d['id'] for d in graph['event_definitions']} == {'whole', 'small', 'large'}


@pytest.mark.parametrize('defect', ['incomplete', 'overlap', 'different_meaning', 'missing_review',
                                     'wrong_clock', 'lost_role', 'changed_reviewed_role', 'incompatible_role',
                                     'wrong_scope', 'multi_case', 'duplicate_case', 'empty'])
def test_partition_failure_preserves_broad_and_hides_children(partition, defect):
    """PURPOSE: Fail closed on each independent proof axis. INPUT: One mutated synthetic proof.
    OUTPUT: Broad with both paths remains executable, staged children remain diagnostics.
    """
    database, graph = partition
    broad, _, large = graph['event_definitions']
    paths = {path['id']: path for path in graph['attribution_paths']}
    if defect in {'incomplete', 'empty'}:
        with sqlite3.connect(database) as con:
            con.execute('UPDATE measures SET category=3 WHERE id=13' if defect == 'incomplete'
                        else 'DELETE FROM measures')
    elif defect == 'overlap':
        large['raw_values'].append(1)
        large['activity_semantics']['citations'].append({'evidence_id': 'C:measures.category:1'})
    elif defect == 'different_meaning':
        broad['partition_reviews']['station']['status'] = 'incompatible'
    elif defect == 'missing_review':
        broad.pop('partition_reviews')
    elif defect == 'wrong_clock':
        large['semantic_signature']['temporal_role'] = 'start'
    elif defect == 'lost_role':
        graph['attribution_paths'].remove(paths['large-observer'])
    elif defect == 'changed_reviewed_role':
        paths['whole-observer']['semantic_relationship'] = {'status': 'supported', 'decision': 'subject'}
        paths['small-observer']['semantic_relationship'] = {'status': 'supported', 'decision': 'subject'}
        paths['large-observer']['semantic_relationship'] = {'status': 'supported', 'decision': 'related'}
    elif defect == 'incompatible_role':
        paths['large-observer']['semantic_relationship'] = {'status': 'unsupported', 'decision': 'subject'}
    elif defect == 'wrong_scope':
        paths['large-observer']['applicability']['condition'] = {'kind': 'not_null', 'column': 'station'}
    elif defect in {'multi_case', 'duplicate_case'}:
        for path, restrict in ((paths['whole-observer'], ''), (paths['large-observer'], ' AND category = 2')):
            key = 'station' if defect == 'multi_case' else 'observer'
            path['case_map']['map_sql'] += f' UNION ALL SELECT json_array(id), json_array({key}) '                                          f'FROM measures WHERE id=12{restrict}'
    final = apply_carrier_policy(graph, database)
    assert [d['id'] for d in final['event_definitions']] == ['whole']
    assert {p['id'] for p in final['attribution_paths']} == {'whole-station', 'whole-observer'}
    assert {d['id'] for d in final['pending_event_definitions']} == {'small', 'large'}
    assert final['retired_event_definitions'] == []


def test_partition_review_validates_scope_and_keeps_partial_answer():
    """PURPOSE: Verify independently valid judgments survive a bad sibling answer.
    INPUT: Scripted reviewed partition, omitted path and an unoffered partition ID.
    OUTPUT: Native supported partition only, with focused path/partition findings.
    """
    evidence = {'id': 'scope', 'text': 'Both categories describe the same reading phase.'}
    definitions = [{'id': identifier, 'dictionary': [evidence], 'paths': []}
                   for identifier in ('all', 'alpha', 'beta')]
    definitions[0]['paths'].append({'id': 'path', 'joins': [], 'dictionary': [evidence]})
    payload = {'entity_type': {'id': 'counter'}, 'definitions': definitions,
               'pending_partitions': [{'broad': 'all', 'members': ['alpha', 'beta']}]}

    def create(**request):
        """PURPOSE: Return one offered and one invented alias. INPUT: Native request. OUTPUT: Scripted reply."""
        wire = json.loads(request['messages'][-1]['content'])
        assert wire['focus'] == {'definitions': [], 'paths': [1], 'partitions': [1]}
        assert wire['partitions'] == [{'id': 1, 'broad': 1, 'members': [2, 3]}]
        row = dict(id=1, status='supported', reason='The occurrences share a documented phase.', evidence=[1])
        reply = dict(reviewed=[], paths=[], duplicates=[], partitions=[row, {**row, 'id': 4}])
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(reply)))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    decisions, receipts = review_inventory(payload, client, 'fixture', {},
        focus={'definitions': [], 'paths': [1], 'partitions': [1]})
    assert decisions[0]['partition']['members'] == ['alpha', 'beta']
    assert decisions[0]['partition']['status'] == 'supported'
    assert receipts[0]['decision_findings'] == {'paths_missing': [1], 'partitions_unoffered': [4]}


def test_existing_et_review_routes_a_pending_bundle_to_canonical(partition):
    """PURPOSE: Verify that native ET routing supplies the exact pending proof consumed by Canonical.
    INPUT: Validated route inventory with no role questions and a grounded scripted bundle answer.
    OUTPUT: One targeted ET request publishes the complete proven partition.
    """
    from nl2eventlog.common.event_definition_eligibility import review_entity_events

    database, graph = partition
    fact = {'id': 'C:measures.mark', 'table': 'measures', 'column': 'mark',
            'text': 'Both categories describe the same calibrated reading phase.'}
    graph['event_definitions'][0].pop('partition_reviews')
    bindings = [dict(id=d['id'], ts_id='clock', table='measures', source_row_key=['id'],
                     alpha={'kind': 'column', 'name': d['id']},
                     row_selection=d['row_selection'],
                     extraction_checks=dict.fromkeys(('activity','occurrence','identity','time'), 'supported'))
                for d in graph['event_definitions']]
    for binding, value in zip(bindings[1:], (1, 2)):
        binding['alpha'].update(kind='value', column='category', value=value)
        binding['pending_partition_broad_ids'] = ['whole']
    native = dict(bindings=bindings, timestamps=[{'ts_id': 'clock', 'columns': ['mark']}],
                  concepts=[{'id': 'station', 'name': 'Station'}], attribution_paths=graph['attribution_paths'],
                  event_definition_pair_relationships=graph['event_definition_pair_relationships'])
    received = []

    def create(**request):
        """PURPOSE: Ground the exact bundle offered by the existing role. INPUT: Compact inventory. OUTPUT: Verdict."""
        offer = json.loads(request['messages'][-1]['content'])
        received.append(offer)
        item, = offer['partitions']
        reply = dict(reviewed=[], paths=[], duplicates=[], partitions=[dict(id=item['id'], status='supported',
            reason='The public clock identifies the same reading phase.', evidence=[1])])
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(reply)))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    receipts = review_entity_events(native, {'semantic_statements': [fact]}, database, client, 'fixture')
    assert len(receipts) == 1 and receipts[0]['decision_findings'] == {}
    assert received[0]['focus'] == {'definitions': [], 'paths': [], 'partitions': [1]}
    # The production projection carries the validated native partition receipt across this boundary.
    graph['event_definitions'][0]['partition_reviews'] = bindings[0]['partition_reviews']
    final = apply_carrier_policy(graph, database)
    assert {d['id'] for d in final['event_definitions']} == {'small', 'large'}
