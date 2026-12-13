"""Exercise physical occurrence consolidation with real SQLite branches."""

from contextlib import closing
import json
import math
import sqlite3

import pytest

from nl2eventlog.common.attribution_policy import attribution_adjacency
from nl2eventlog.step3_execute.compile_event_log_sql import (
    ESValidationError,
    OUTPUT_COLUMNS,
    event_source_id,
    extract_event_log,
)
from nl2eventlog.step3_execute.pipeline import compact_repair_result, execution_validation


@pytest.fixture
def occurrence_spec(tmp_path):
    """PURPOSE: Build a selected-PI specification with several real FK routes.
    INPUT: Temporary test directory.
    OUTPUT: SQLite path, accepted ESpec v6 and forward paths to its typed Case population.
    """
    database = tmp_path/'occurrences.sqlite'
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.executescript("""
            CREATE TABLE cases (id TEXT PRIMARY KEY);
            CREATE TABLE events (
                id TEXT PRIMARY KEY, kind TEXT, other_kind TEXT, stamp TEXT, later TEXT,
                integer_clock INTEGER, real_clock REAL,
                owner TEXT REFERENCES cases(id), same_owner TEXT REFERENCES cases(id),
                other_owner TEXT REFERENCES cases(id)
            );
            INSERT INTO cases VALUES ('C1'), ('C2');
            INSERT INTO events VALUES
                ('E1', 'D', 'D', '2026-03-01 10:00:00', '2026-03-01 11:00:00', 1, 1.0, 'C1', 'C1', 'C2'),
                ('E2', 'D', 'D', '2026-03-01 10:00:00', '2026-03-01 11:00:00', 1, 1.0, 'C1', 'C1', 'C2');
        """)
    paths = {edge['left_columns'][0]: [edge] for edge in attribution_adjacency([
        {'id': f'R:events.{column}', 'kind': 'declared', 'child_table': 'events',
         'parent_table': 'cases', 'columns': [[column, 'id']]}
        for column in ('owner', 'same_owner', 'other_owner')
    ])['events']}
    entity = 'ET:case'
    mapping = {
        'id': 'IM:case', 'representation_id': 'O:cases', 'entity_type_id': entity,
        'table': 'cases', 'key_columns': ['id'], 'key_types': ['text'],
        'identity_scope_id': 'NS:case', 'mapping_kind': 'direct_key', 'scope': 'all_rows',
        'validation': {'status': 'pass'},
    }
    anchor = {'table': 'cases', 'columns': ['id'], 'entity_type_id': entity}
    source = {
        'table': 'events', 'encoding': 'row', 'activity_column': 'kind',
        'event_identity': {'namespace': 'events', 'key_columns': ['id']},
        'case_attribution': {
            'anchor': {'table': 'cases', 'columns': ['id']},
            'relationship_path': paths['owner'], 'entity_instance_map_id': mapping['id'],
            'multiplicity_policy': {'expected': 'single'},
        },
        'row_condition': {'kind': 'equals', 'column': 'id', 'value': 'E1'},
        'missing_values': dict.fromkeys(('case', 'event_key', 'activity', 'timestamp'), 'drop'),
    }
    source_id = event_source_id(source)
    rule = {
        'id': 'rule:primary', 'source_id': source_id, 'source_event_definition_id': 'E:events:primary',
        'label': 'Dispatch', 'raw_values': ['D'],
        'timestamp': {'kind': 'direct', 'column': 'stamp', 'columns': ['stamp'], 'format': 'iso_datetime'},
        'timestamp_pairing': {'occurrence_discriminator': 'TS:events.stamp'},
    }
    spec = {
        'es_version': 6, 'status': 'accepted',
        'case': {**anchor, 'population': {'status': 'valid', 'entity_type_id': entity, 'maps': [mapping]}},
        'event_sources': {source_id: source}, 'event_rules': [rule],
        'pi_materialization_contract': {
            'policy': 'validated_selected_event_definitions', 'request_mode': 'explicit',
            'selected_event_definition_ids': [rule['source_event_definition_id']],
        },
    }
    return database, spec, paths


def add_projection(spec, *, source_changes, rule_changes):
    """PURPOSE: Add a second physical SQL branch to the accepted test ESpec.
    INPUT: Primary ESpec and the fields that distinguish the new source and rule.
    OUTPUT: New source ID; mutates the ESpec and updates the selected ED inventory.
    """
    primary = spec['event_rules'][0]
    source = {**spec['event_sources'][primary['source_id']], **source_changes}
    source_id = event_source_id(source)
    assert source_id != primary['source_id']
    spec['event_sources'][source_id] = source
    rule = {**primary, 'id': 'rule:alternate', 'source_id': source_id, **rule_changes}
    spec['event_rules'].append(rule)
    spec['pi_materialization_contract']['selected_event_definition_ids'] = sorted(
        {item['source_event_definition_id'] for item in spec['event_rules']})
    return source_id


@pytest.mark.parametrize('provenance', ['identical', 'definition', 'path'])
def test_consolidates_equivalent_projections(occurrence_spec, provenance):
    """PURPOSE: Consolidate equal occurrences with identical, ED, or path provenance.
    INPUT: Two real projections with equal case, activity and timestamp.
    OUTPUT: One record, unchanged public SQL schema and a representative in diagnostics.
    """
    database, spec, paths = occurrence_spec
    primary_rule = spec['event_rules'][0]
    primary_source = spec['event_sources'][primary_rule['source_id']]
    if provenance == 'identical':
        source_changes = {'row_condition': {'kind': 'and', 'conditions': [
            primary_source['row_condition'], {'kind': 'not_null', 'column': 'id'}]}}
        rule_changes = {}
    elif provenance == 'definition':
        source_changes = {'activity_column': 'other_kind'}
        rule_changes = {'source_event_definition_id': 'E:events:alternate'}
    else:
        source_changes = {'case_attribution': {
            **primary_source['case_attribution'], 'relationship_path': paths['same_owner']}}
        rule_changes = {}
    alternate_source = add_projection(spec, source_changes=source_changes, rule_changes=rule_changes)
    report = execution_validation(database, spec)
    assert report['passed'], report['issues']
    row, = report['event_log']
    assert tuple(row) == OUTPUT_COLUMNS
    choice = report['diagnostics']['occurrence_deduplication']
    winner_source = (alternate_source if provenance == 'definition'
                     else min(spec['event_sources']))
    assert choice == {
        'collapsed_rows': 1, 'collapsed_occurrences': 1, 'sample': [{
            'source_occurrence_id': row['source_occurrence_id'], 'source_id': winner_source,
            'source_event_definition_id': rule_changes.get(
                'source_event_definition_id', primary_rule['source_event_definition_id']),
            'input_rows': 2,
        }],
    }
    receipt = compact_repair_result({'report': {'execution': report}})
    assert receipt['report']['execution']['diagnostics']['occurrence_deduplication'] == choice
    with closing(sqlite3.connect(database)) as conn:
        conn.row_factory = sqlite3.Row
        assert [dict(item) for item in conn.execute(report['sql'])] == [row]


@pytest.mark.parametrize(('conflict', 'case_count'), [
    ('activity', 1), ('case', 2), ('timestamp', 1), ('timestamp_storage_type', 1),
])
def test_rejects_incompatible_occurrence_values(occurrence_spec, conflict, case_count):
    """PURPOSE: Preserve hard failures for conflicting activity, case and time.
    INPUT: A selected ESpec with two projections for one source occurrence.
    OUTPUT: Existing conflict exception and the correct number of case variants.
    """
    database, spec, paths = occurrence_spec
    primary = spec['event_rules'][0]
    source = spec['event_sources'][primary['source_id']]
    source_changes = {'activity_column': 'other_kind'}
    rule_changes = {'source_event_definition_id': 'E:events:alternate'}
    if conflict == 'activity':
        rule_changes['label'] = 'Receive'
    elif conflict == 'case':
        source_changes['case_attribution'] = {
            **source['case_attribution'], 'relationship_path': paths['other_owner']}
    elif conflict == 'timestamp':
        rule_changes['timestamp'] = {**primary['timestamp'], 'column': 'later', 'columns': ['later']}
    else:
        primary['timestamp'] = {'kind': 'epoch_seconds', 'column': 'integer_clock', 'columns': ['integer_clock']}
        rule_changes['timestamp'] = {'kind': 'epoch_seconds', 'column': 'real_clock', 'columns': ['real_clock']}
    add_projection(spec, source_changes=source_changes, rule_changes=rule_changes)
    with pytest.raises(ESValidationError, match='^Event identity conflicts: ') as raised:
        extract_event_log(database, spec)
    evidence, = json.loads(str(raised.value).split(': ', 1)[1])
    assert evidence['variants'] == 2
    assert evidence['case_count'] == case_count


def test_keeps_distinct_occurrences_with_equal_output_values(occurrence_spec):
    """PURPOSE: Preserve distinct source rows that share case, activity and time.
    INPUT: One branch over both physically distinct rows in the fixture.
    OUTPUT: Two events with equal business fields and different occurrence IDs.
    """
    database, spec, _ = occurrence_spec
    rule = spec['event_rules'][0]
    source = {**spec['event_sources'][rule['source_id']], 'row_condition': None}
    rule['source_id'] = event_source_id(source)
    spec['event_sources'] = {rule['source_id']: source}
    _, (first, second), diagnostics = extract_event_log(database, spec)
    assert all(first[key] == second[key] for key in ('case_id', 'activity', 'timestamp'))
    assert first['source_occurrence_id'] != second['source_occurrence_id']
    assert diagnostics['occurrence_deduplication']['collapsed_rows'] == 0


def test_representative_is_repeatable(occurrence_spec):
    """PURPOSE: Keep both record and representative provenance independent of branch order.
    INPUT: Two equivalent ED projections and repeated execution of their frozen specification.
    OUTPUT: Identical results on repeat and identical provenance after reversing the rule order.
    """
    database, spec, _ = occurrence_spec
    add_projection(spec, source_changes={'activity_column': 'other_kind'},
                   rule_changes={'source_event_definition_id': 'E:events:alternate'})
    first = extract_event_log(database, spec)
    assert extract_event_log(database, spec) == first
    spec['event_rules'].reverse()
    _, rows, diagnostics = extract_event_log(database, spec)
    assert rows == first[1]
    assert diagnostics['occurrence_deduplication'] == first[2]['occurrence_deduplication']


@pytest.mark.parametrize('variant', ['identical', 'activity', 'case', 'timestamp', 'separate_encoding'])
def test_row_and_column_occurrence_discriminators(occurrence_spec, variant):
    """PURPOSE: Exercise the existing conflict and consolidation pipeline across encoding branches.
    INPUT: Shared physical discriminator, or independent encoding without alternative evidence.
    OUTPUT: One identical assignment, a rejected conflict, or two distinct occurrences.
    """
    database, spec, paths = occurrence_spec
    primary = spec['event_rules'][0]
    source = spec['event_sources'][primary['source_id']]
    primary['physical_occurrence_discriminator'] = 'row_event:TS:events.stamp'
    source_changes = {'encoding': 'column', 'activity_column': None}
    rule_changes = {'source_event_definition_id': 'E:events:column', 'raw_values': [],
                    'timestamp_pairing': None}
    if variant == 'activity':
        rule_changes['label'] = 'Receipt'
    elif variant == 'case':
        source_changes['case_attribution'] = {
            **source['case_attribution'], 'relationship_path': paths['other_owner']}
    elif variant == 'timestamp':
        rule_changes['timestamp'] = {**primary['timestamp'], 'column': 'later', 'columns': ['later']}
    add_projection(spec, source_changes=source_changes, rule_changes=rule_changes)
    if variant == 'separate_encoding':
        del spec['event_rules'][-1]['physical_occurrence_discriminator']
    if variant in {'activity', 'case', 'timestamp'}:
        with pytest.raises(ESValidationError, match='Event identity conflicts'):
            extract_event_log(database, spec)
    else:
        _, rows, diagnostics = extract_event_log(database, spec)
        count = 2 if variant == 'separate_encoding' else 1
        assert len(rows) == len({row['source_occurrence_id'] for row in rows}) == count
        assert diagnostics['occurrence_deduplication']['collapsed_rows'] == 2 - count


def test_native_occurrence_keys_distinguish_integer_and_text_rows(occurrence_spec):
    """PURPOSE: Preserve distinct source rows whose keys only differ by SQLite storage class.
    INPUT: An accepted ES with native scalar source keys and two rows with equal business outputs.
    OUTPUT: Both occurrences, with distinct physical source keys and no consolidation.
    """
    database, spec, _ = occurrence_spec
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.executescript("""
            DROP TABLE events;
            CREATE TABLE events (id PRIMARY KEY, kind TEXT, stamp TEXT, owner TEXT REFERENCES cases(id));
            INSERT INTO events VALUES (1, 'D', '2026-03-01 10:00:00', 'C1'),
                                      ('1', 'D', '2026-03-01 10:00:00', 'C1');
        """)
    rule = spec['event_rules'][0]
    source = spec['event_sources'][rule['source_id']]
    source = {**source, 'event_identity': {**source['event_identity'], 'key_encoding': 'sqlite_scalar'},
              'row_condition': None}
    rule['source_id'] = event_source_id(source)
    spec['event_sources'] = {rule['source_id']: source}
    _, rows, diagnostics = extract_event_log(database, spec)
    assert {row['source_record_id'] for row in rows} == {'[1]', '["1"]'}
    assert len({row['source_occurrence_id'] for row in rows}) == 2
    assert len({(row['case_id'], row['activity'], row['timestamp']) for row in rows}) == 1
    assert diagnostics['occurrence_deduplication']['collapsed_rows'] == 0


def test_legacy_timezone_prose_cannot_block_publication(occurrence_spec):
    """PURPOSE: Keep legacy ESpecs executable with invalid optional zone data.
    INPUT: A saved-style ESpec with timezone prose. OUTPUT: Raw clock, null zone and durable chronology diagnostics.
    """
    database, spec, _ = occurrence_spec
    spec["event_rules"][0]["timestamp"]["timezone"] = "The original clock is recorded in UTC. " * 20
    result = execution_validation(database, spec)
    assert result["passed"], result["issues"]
    row, = result["event_log"]
    assert row["timestamp"] == row["timestamp_raw_value"] == "2026-03-01 10:00:00"
    assert row["timestamp_timezone"] is None
    receipt = compact_repair_result({"report": {"execution": result}})
    assert receipt["report"]["execution"]["diagnostics"]["timestamp_order"] == {
        "source_value_cases": 1, "comparison_key_cases": 0, "wall_clock_only_cases": 1, "incomparable_cases": 0,
    }


def test_partial_failure_keeps_all_conflicts_and_the_independent_definition(occurrence_spec):
    """PURPOSE: Exercise complete conflict provenance beyond the human display limit.
    INPUT: Two disjoint collision groups and one independent ED with the same physical discriminator.
    OUTPUT: All conflicting contributors identified and the independent ED retained.
    """
    from copy import deepcopy
    from nl2eventlog.step3_execute.execute_interpretation import localized_failures

    database, spec, _ = occurrence_spec
    primary = spec['event_rules'][0]
    prototype = spec['event_sources'][primary['source_id']]
    spec['event_sources'] = {}
    spec['event_rules'] = []
    keys = [f'K{i:02}' for i in range(13)]
    with closing(sqlite3.connect(database)) as db, db:
        db.execute('DELETE FROM events')
        db.executemany(
            "INSERT INTO events (id,kind,other_kind,stamp,owner) VALUES (?,'D','D','2026-03-01','C1')",
            [(key,) for key in keys],
        )
    selections = [
        ('left:a', 'kind', keys[:11], 'First'),
        ('left:b', 'other_kind', keys[:11], 'Second'),
        ('right:a', 'kind', keys[11:12], 'Third'),
        ('right:b', 'other_kind', keys[11:12], 'Fourth'),
        ('independent', 'kind', keys[12:], 'Fifth'),
    ]
    for identifier, activity_column, values, label in selections:
        source = {**prototype, 'activity_column': activity_column,
                  'row_condition': {'kind': 'in', 'column': 'id', 'values': values}}
        source_id = event_source_id(source)
        spec['event_sources'][source_id] = source
        spec['event_rules'].append({
            **primary, 'id': identifier, 'source_event_definition_id': identifier, 'source_id': source_id,
            'label': label, 'physical_occurrence_discriminator': 'one_source_clock',
        })
    contract = spec['pi_materialization_contract']
    contract['selected_event_definition_ids'] = [selection[0] for selection in selections]
    failed = execution_validation(database, spec)
    assert not failed['passed']
    error = failed['issues'][0]['evidence']['error']
    assert len(json.loads(error.removeprefix('Event identity conflicts: '))) == 10
    assert len(failed['identity_conflicts']) == 12
    report = {'failure_codes': ['sql_execution_failed'], 'execution': failed}
    affected = localized_failures({'es': spec, 'execution_review': {'report': report}})
    assert set(affected) == {'left:a', 'left:b', 'right:a', 'right:b'}
    partial = deepcopy(spec)
    partial['event_rules'] = [rule for rule in partial['event_rules'] if rule['id'] not in affected]
    partial['event_sources'] = {rule['source_id']: partial['event_sources'][rule['source_id']]
                                for rule in partial['event_rules']}
    partial['pi_materialization_contract']['selected_event_definition_ids'] = ['independent']
    _, rows, _ = extract_event_log(database, partial)
    assert [row['source_event_definition_id'] for row in rows] == ['independent']


def test_probe_preserves_typed_keys_and_database_collation():
    """PURPOSE: Preserve distinct source IDs and the schema's FK equality during live validation.
    INPUT: Typeless PK values INTEGER 1 and TEXT '1' with NOCASE FK values.
    OUTPUT: Two valid source keys with a maximum of one Case per physical occurrence.
    """
    from nl2eventlog.step3_execute.retrieve_extraction_bindings import _identity, _rule_probe
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE cases(id TEXT COLLATE NOCASE PRIMARY KEY);
            CREATE TABLE events(id PRIMARY KEY, owner TEXT COLLATE NOCASE REFERENCES cases(id), stamp TEXT);
            INSERT INTO cases VALUES ('A'),('B');
            INSERT INTO events VALUES (1,'a','2026-01-01'),('1','b','2026-01-01');
        """)
        identity = _identity(db, {'name': 'events', 'key_candidates': [{'columns': ['id']}]}, {}, 'reject')
        path = attribution_adjacency([{'id': 'owner', 'kind': 'declared', 'child_table': 'events',
            'parent_table': 'cases', 'columns': [('owner', 'id')]}])['events']
        proof = _rule_probe(db, {'source_table': 'events'}, {'table': 'cases', 'columns': ['id']}, path,
                            identity, {'kind': 'direct', 'column': 'stamp'},
                            source_condition={'kind': 'not_null', 'column': 'stamp'})
    assert proof['event_rows'] == proof['linked_events'] == proof['event_case_pairs'] == 2
    assert proof['max_cases_per_event'] == 1


def test_compiler_preserves_binary64_and_blob_keys(occurrence_spec):
    """PURPOSE: Preserve each real and BLOB identity across probing, SQL and publication.
    INPUT: Distinct adjacent REALs, BLOBs and other SQLite scalar keys without column affinity.
    OUTPUT: Every exact source key with the matching emitted Event ID.
    """
    from nl2eventlog.common.sqlite_key_codec import decode_key_value
    from nl2eventlog.step3_execute.retrieve_extraction_bindings import _rule_probe

    database, spec, paths = occurrence_spec
    values = [1, '1', '01', 2.0, math.nextafter(2.0, math.inf), 5e-324,
              1.7976931348623157e308, -9.958300178777251e265, b'01', b'\x0001']
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.executescript("""
            DROP TABLE events;
            CREATE TABLE events (id PRIMARY KEY, kind TEXT, stamp TEXT, owner TEXT REFERENCES cases(id));
        """)
        conn.executemany("INSERT INTO events VALUES (?,'D','2026-01-01','C1')", [(item,) for item in values])
        rule = spec['event_rules'][0]
        old_source = spec['event_sources'].pop(rule['source_id'])
        source = {**old_source, 'event_identity': {**old_source['event_identity'], 'key_encoding': 'sqlite_scalar'},
                  'row_condition': {'kind': 'not_null', 'column': 'id'}}
        rule['source_id'] = event_source_id(source)
        spec['event_sources'][rule['source_id']] = source
        proof = _rule_probe(conn, {'source_table': 'events'}, {'table': 'cases', 'columns': ['id']},
                            paths['owner'], source['event_identity'], rule['timestamp'],
                            source_condition=source['row_condition'])
    assert proof['event_rows'] == proof['event_case_pairs'] == len(values)
    _, rows, _ = extract_event_log(database, spec)
    assert len(rows) == len(values)
    decoded = set()
    for row in rows:
        raw, = json.loads(row['source_record_id'])
        value = decode_key_value(raw)
        decoded.add((type(value), value))
        assert json.loads(row['event_id'])[1] == [raw]
    assert decoded == {(type(value), value) for value in values}


@pytest.mark.skipif(sqlite3.sqlite_version_info < (3, 35), reason='SQLite materialization hint availability')
def test_case_key_materialization_preserves_projection_and_conflicts(occurrence_spec):
    """PURPOSE: Keep materialized Case joins equivalent for standard and conflicted outputs.
    INPUT: Typed Case ESpec and a secondary path to a different Case. OUTPUT: Same rows as the nonmaterialized plan.
    """
    from nl2eventlog.step3_execute.compile_event_log_sql import compile_conflict_diagnostics, compile_es

    database, spec, paths = occurrence_spec
    primary=spec['event_sources'][spec['event_rules'][0]['source_id']]
    for different_case in (False, True):
        if different_case:
            add_projection(spec,source_changes={'case_attribution':{
                **primary['case_attribution'],'relationship_path':paths['other_owner']}},
                rule_changes={'source_event_definition_id':'E:events:alternate'})
        queries=(compile_es(spec),compile_conflict_diagnostics(spec,include_contributors=True))
        with closing(sqlite3.connect(database)) as con:
            for query in queries:
                assert 'raw_event_rows AS MATERIALIZED' in query
                materialized=list(con.execute(query))
                previous=list(con.execute(query.replace('raw_event_rows AS MATERIALIZED','raw_event_rows AS',1)))
                assert materialized==previous
            assert bool(list(con.execute(queries[1])))==different_case
