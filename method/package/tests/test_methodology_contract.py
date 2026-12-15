"""Independent SQLite fixtures for public methodology contracts."""

from contextlib import closing
import json
import sqlite3
from types import SimpleNamespace

import pytest

from examples.run import ExampleClient
from nl2eventlog.common.artifacts import digest, read, value_digest, write
from nl2eventlog.common.carrier_values import carrier_equality, carrier_key
from nl2eventlog.common.database_io import read_physical_schema
from nl2eventlog.common.entity_population import population_cte, validate_population
from nl2eventlog.eeg.eeg_store import INDEX_VERSION, EEGStore
from nl2eventlog.runtime import prepare_eeg, save_eeg
from nl2eventlog.step1_understand.discover_table_references import discover_references
from nl2eventlog.step1_understand.eeg_configuration import DbuConfig
from nl2eventlog.step1_understand.interpret_event_definitions import measure_value_clocks
from nl2eventlog.step1_understand.resolve_activity_meanings import code_table_evidence, deterministic_meanings
from nl2eventlog.step1_understand.validate_event_attribution_paths import enumerate_attribution_paths
from nl2eventlog.step1_understand.validate_event_semantics import build_binding_pair_relationships
from nl2eventlog.step1_understand.validate_table_relationships import build_relations
from nl2eventlog.step2_retrieve_and_interpret.bind_selection import structural_view
from nl2eventlog.step2_retrieve_and_interpret.catalog import load_case
from nl2eventlog.step2_retrieve_and_interpret.minimal_evidence import make_evidence
from nl2eventlog.step3_execute.compile_event_log_sql import group_rules_by_source
from nl2eventlog.step3_execute.extraction import build_extraction_specification, extract, prepare_extraction
from nl2eventlog.step3_execute.pipeline import execution_validation, reusable_execution


class ContractClient(ExampleClient):
    """Return local responses for grounded construction of the synthetic carrier."""

    def create(self, **kwargs):
        """PURPOSE: Script carrier admission and delegate other fixture review responses.
        INPUT: SDK request using the public role schemas. OUTPUT: SDK-shaped response, without a network call.
        """
        role = kwargs['response_format']['json_schema']['name']
        if role == 'column_activity_semantics':
            body = kwargs['messages'][-1]['content']
            packet = json.loads(body.split('\n', 1)[1].rsplit('\n', 1)[0])
            column = packet['timestamp_unit']['columns'][0]
            ref = f'C:work.{column}'
            quote = next(item['text'] for item in packet['evidence'] if item['id'] == ref)
            decision = dict(status='supported', activity_name={
                'started_at': 'Job started', 'finished_at': 'Job completed'}[column],
                occurrence='supported', time_role='business_occurrence',
                reason='The clock describes when this phase of the job occurred.',
                citations=[{'evidence_id': ref, 'quote': quote}])
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content=json.dumps(decision)))], usage=None)
        if role != 'carrier_evidence':
            return super().create(**kwargs)
        self.roles.append(role)
        body = kwargs['messages'][1]['content']
        payload = json.loads(body.split('\n', 1)[1].rsplit('\n', 1)[0])
        decisions = []
        if payload.get('task') == 'event_encoding_identification':
            decisions = [
                {'id': candidate['id'], 'decision': 'carrier', 'evidence_ids': candidate['evidence_ids'][:1]}
                for candidate in payload['candidates'] if candidate['column'] == 'job_code']
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps({'decisions': decisions}), refusal=None), finish_reason='stop')], usage=None)


@pytest.fixture
def typed_work(tmp_path):
    """PURPOSE: Build the canonical EEG for mixed SQLite codes and two actual clocks.
    INPUT: Test directory. OUTPUT: SQLite snapshot and prepared EEG built with local responses.
    """
    database, dictionary = tmp_path/'work.sqlite', tmp_path/'dictionary.json'
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.executescript("""
            CREATE TABLE work(job_id INTEGER PRIMARY KEY, job_code, started_at TEXT, finished_at TEXT);
            INSERT INTO work VALUES
                (1,1,'2025-01-01 10:00:00','2025-01-01 10:00:00'),
                (2,'1','2025-01-01 10:00:00','2025-01-01 10:00:00'),
                (3,1.0,'2025-01-01 10:00:00','2025-01-01 10:00:00'),
                (4,'1.0','2025-01-01 10:00:00','2025-01-01 10:00:00');
        """)
    dictionary.write_text(json.dumps({'work': {'description': 'One inspection or calibration job per record.',
        'columns': {'job_id': {'description': 'Unique job identifier.'},
                    'job_code': {'description': 'Activity code, 1 for inspection and 1.0 for calibration.',
                                 'code_meanings': {'1': 'inspection', '1.0': 'calibration'}},
                    'started_at': {'description': 'Actual job start time.'},
                    'finished_at': {'description': 'Actual job completion time.'}}}}))
    config = DbuConfig(repair=False, semantic_signatures=False)
    eeg = prepare_eeg(database, dictionary, build_client=ContractClient(), config=config, cache=tmp_path/'cache')
    return database, eeg


def bind_existing_definitions(database, eeg, identifiers):
    """PURPOSE: Exercise the canonical PI-to-execution handoff with an explicit fixture selection.
    INPUT: Database, prepared EEG and ED IDs from that EEG. OUTPUT: Verified execution closure.
    """
    target, = [entity['id'] for entity in eeg.graph['entity_types'] if entity['population']['status'] == 'valid']
    with eeg.index.open(database) as lookup:
        projection, evidence, scopes, _ = load_case(lookup, target)
    choices = [{'event_definition_id': card['id'], 'path_id': card['paths'][0]['id']}
               for card in evidence['events'] if card['id'] in identifiers]
    assert {c['event_definition_id'] for c in choices} == set(identifiers)
    plan = {'selection_status': 'selected', 'case_et_id': target, 'case_scope_id': '', 'events': choices}
    view, issues = structural_view(evidence, scopes, plan, 'explicit')
    assert not issues
    intent = {'objective': 'Inspect job events', 'case_intent': 'job',
              'activity_intent': 'recorded job events', 'activity_mode': 'explicit'}
    bound = {'status': 'bound', 'pi': view['process_information'], 'binding': {
        'projection': projection, 'view': view, 'question': 'For each job, extract the selected events.',
        'intent': intent, 'index_snapshot_id': eeg.index.snapshot_id,
        'database_fingerprint': eeg.graph['database_fingerprint']}}
    closure = prepare_extraction(database, eeg.index, bound)
    assert closure['status'] == 'ready', closure
    return closure


def test_typed_value_identity_counts_filters_and_mapping(typed_work):
    """PURPOSE: Exercise exact typed selection and SQL mappings after a real Stage 1 build.
    INPUT: INTEGER, REAL, and two TEXT codes. OUTPUT: Unique clock-specific EDs, exact rows and ED provenance.
    """
    database, eeg = typed_work
    original = value_digest(eeg.graph), digest(eeg.index.path)
    definitions = [event for event in eeg.graph['event_definitions'] if event['source_kind'] == 'row_activity']
    assert len({event['id'] for event in definitions}) == len(definitions) == 8
    assert 'E:work:value:job_code=1@TS:work.started_at' in {event['id'] for event in definitions}
    starts = {carrier_key(event['raw_values'][0]): event for event in definitions
              if event['ts_id'] == 'TS:work.started_at'}
    expected = {('integer', 1): 1, ('text', '1'): 2, ('real', 1.0): 3, ('text', '1.0'): 4}
    definition_to_row = {starts[code]['id']: row for code, row in expected.items()}
    paths = {path['event_definition_id']: path for path in eeg.graph['attribution_paths']}
    with closing(sqlite3.connect(database)) as connection:
        for code, row_id in expected.items():
            stats, = measure_value_clocks(connection, 'work', 'job_code', code[1],
                                          [{'ts_id': 'TS:work.started_at', 'columns': ['started_at']}])
            assert stats['population_count'] == stats['support_count'] == 1
            event = starts[code]
            case_map = paths[event['id']]['case_map']
            source, _ = connection.execute(case_map['map_sql'], case_map['map_parameters']).fetchone()
            assert json.loads(source) == [row_id]
            closure = bind_existing_definitions(database, eeg, {event['id']})
            result = extract(database, closure)
            row, = result['rows']
            assert result['status'] == 'accepted'
            assert json.loads(row['source_record_id']) == [row_id]
            assert row['activity'] == event['activity_label']
            assert row['source_event_definition_id'] == event['id']
            assert json.loads(row['activity_original']) == {'type': code[0], 'value': code[1]}
    closure = bind_existing_definitions(database, eeg, set(definition_to_row))
    es = build_extraction_specification(closure)
    assert es == build_extraction_specification(closure)
    assert len(group_rules_by_source(es)) == 1
    result = extract(database, closure, es)
    replay = extract(database, closure, es)
    assert (result['sql'], result['rows']) == (replay['sql'], replay['rows'])
    assert result['status'] == 'accepted'
    assert {row['source_event_definition_id']: json.loads(row['source_record_id'])[0]
            for row in result['rows']} == definition_to_row
    assert {row['source_event_definition_id']: row['activity'] for row in result['rows']} == {
        event['id']: event['activity_label'] for event in starts.values()}
    assert (value_digest(eeg.graph), digest(eeg.index.path)) == original


def test_affinity_collation_and_codebook_evidence(tmp_path):
    """PURPOSE: Keep SQLite affinity and declared-codebook comparison separate from carrier selection.
    INPUT: Declared TEXT/NOCASE and NUMERIC columns plus a mixed-type codebook.
    OUTPUT: Stored-type matching, native collation, and typed codebook meanings.
    """
    database = tmp_path/'affinity.sqlite'
    dictionary = {'columns': [], 'tables': [], 'evidence_text': {}}
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.executescript("""
            CREATE TABLE cases(text_code TEXT COLLATE NOCASE, number_code NUMERIC);
            INSERT INTO cases VALUES (1, '1.0'), ('Alpha', 1.5);
            CREATE TABLE codes(id PRIMARY KEY, label TEXT);
            INSERT INTO codes VALUES (1, 'Inspection'), ('1', 'Calibration');
            CREATE TABLE items(carrier REFERENCES codes(id));
            INSERT INTO items VALUES (1), ('1');
            CREATE TABLE numeric_codes(id INTEGER PRIMARY KEY, label TEXT);
            INSERT INTO numeric_codes VALUES (1, 'Dispatch');
            CREATE TABLE numeric_items(carrier REFERENCES numeric_codes(id));
            INSERT INTO numeric_items VALUES (1), (1.0), ('1');
        """)
        assert connection.execute("SELECT typeof(text_code), typeof(number_code) FROM cases").fetchall() == [
            ('text', 'integer'), ('text', 'real')]
        for field, value, count in (('text_code', 1, 0), ('text_code', '1', 1),
                                    ('text_code', 'alpha', 1), ('number_code', 1.0, 0), ('number_code', 1, 1)):
            where = carrier_equality(field, value)
            assert connection.execute(f'SELECT COUNT(*) FROM cases WHERE {where}').fetchone() == (count,)
        tables, _ = read_physical_schema(database, dictionary)
        schema = {table.name: table for table in tables}
        for table, expected in (
            ('items', {('integer', 1): 'Inspection', ('text', '1'): 'Calibration'}),
            ('numeric_items', {('integer', 1): 'Dispatch', ('real', 1.0): 'Dispatch', ('text', '1'): 'Dispatch'}),
        ):
            lookup = code_table_evidence(connection, schema[table], 'carrier', schema, dictionary)
            assert {key: deterministic_meanings({}, key[1], lookup)['code_meaning'] for key in lookup} == expected


def test_physical_identity_survives_canonical_binding(typed_work):
    """PURPOSE: Follow exclusive ownership through Stage 3 on equal-valued distinct clocks.
    INPUT: Typed carrier occurrences and a retired generic alias.
    OUTPUT: No duplicate selectable owner and two physically independent events.
    """
    database, eeg = typed_work
    definitions = eeg.graph['event_definitions']
    carrier = [d for d in definitions if d['source_kind'] == 'row_activity' and
               len(d['raw_values']) == 1 and carrier_key(d['raw_values'][0]) == ('integer', 1)]
    start, = [d for d in carrier if d['ts_id'].endswith('started_at')]
    broad, = [d for d in eeg.graph['retired_event_definitions']
              if d['source_kind'] == 'column_event' and d['ts_id'] == start['ts_id']]
    assert broad['id'] not in {d['id'] for d in definitions}
    assert start['id'] in eeg.graph['event_definition_migration'][broad['id']]['replacement_ids']
    assert not any(path['event_definition_id']==broad['id'] for path in eeg.graph['attribution_paths'])
    separate = extract(database, bind_existing_definitions(database, eeg, {d['id'] for d in carrier}))
    assert separate['status'] == 'accepted'
    assert len({r['timestamp'] for r in separate['rows']}) == 1
    assert len({r['source_occurrence_id'] for r in separate['rows']}) == 2


def test_a_shared_clock_does_not_prove_independent_encodings_are_alternatives():
    """PURPOSE: Require compatible Stage 1 occurrence semantics before sharing a discriminator.
    INPUT: A supported row ED and independently scoped column ED using one Timestamp Unit.
    OUTPUT: No shared physical token inferred from the Timestamp Unit alone.
    """
    semantics = {'status': 'supported', 'occurrence_status': 'supported'}
    timestamp = {'ts_id': 'TS:work.at', 'semantic_role': 'business_occurrence'}
    row = {'id': 'E:row', 'table': 'work', 'ts_id': timestamp['ts_id'], 'alpha': {'kind': 'value'},
           'encoding_interpretation': 'row', 'activity_semantics': semantics}
    column = {'id': 'E:column', 'table': 'work', 'ts_id': timestamp['ts_id'], 'alpha': {'kind': 'column'},
              'encoding_interpretation': 'column', 'activity_semantics': semantics,
              'documented_source_conditions': [{'kind': 'state_transition', 'column': 'phase'}]}
    relationship, = build_binding_pair_relationships([row, column], [timestamp])
    assert relationship['relationship'] == 'unknown'
    assert all('physical_occurrence_discriminator' not in ed for ed in (row, column))


def test_self_scope_is_filtered_and_distinct_table_roles_survive(tmp_path):
    """PURPOSE: Match the executable scope menu to the simple-path population contract.
    INPUT: Two documented sibling self-FKs and separate-table control FKs to the same Person ET.
    OUTPUT: Only the two executable scopes, separate role-specific paths and a zero-hop own path.
    """
    db = tmp_path/'people.sqlite'
    with closing(sqlite3.connect(db)) as connection, connection:
        connection.executescript("""
            CREATE TABLE people(id INTEGER PRIMARY KEY, manager INTEGER UNIQUE REFERENCES people(id),
                                mentor INTEGER UNIQUE REFERENCES people(id), code TEXT, at TEXT);
            CREATE TABLE assignments(id INTEGER PRIMARY KEY, manager INTEGER UNIQUE REFERENCES people(id),
                                     mentor INTEGER UNIQUE REFERENCES people(id), code TEXT, at TEXT);
            INSERT INTO people VALUES (10,NULL,NULL,NULL,NULL), (20,NULL,NULL,NULL,NULL),
                (30,10,20,'X','2026-01-01');
            INSERT INTO assignments VALUES (50,10,20,'X','2026-01-01');
        """)
    dd = {'tables': [], 'evidence_text': {}, 'columns': [
        {'id': f'C:{table}.{role}', 'table': table, 'column': role,
         'definition': role + ' person', 'reference_role': role}
        for table in ('people', 'assignments') for role in ('manager', 'mentor')]}
    tables, _ = read_physical_schema(db, dd)
    references, _ = discover_references(db, tables, dd, build_relations(db, tables, dd))
    entity = 'ET:Person'
    mapping = {'id': 'IM:people', 'representation_id': 'O:people', 'table': 'people', 'key_columns': ['id'],
               'identity_scope_id': 'people', 'entity_type_id': entity, 'mapping_kind': 'direct_key',
               'scope': 'all_rows', 'validation': {'status': 'pass'}}
    population = {'status': 'valid', 'entity_type_id': entity, 'maps': [mapping]}
    target = {'id': entity, 'kind': 'identity', 'members': ['O:people'], 'case_key': {'fields': ['id']},
              'population': population}
    objects = [{'id': 'O:' + table, 'table': table, 'pk': ['id']} for table in ('people', 'assignments')]
    bindings = [{'id': 'E:' + table, 'table': table, 'alpha': {'kind': 'value', 'column': 'code', 'value': 'X'},
                 'occurrence_time_source': {'columns': ['at']}} for table in ('people', 'assignments')]
    paths = enumerate_attribution_paths(db, bindings, objects, [target], references, [], dictionary=dd)
    assert [p['joins'] for p in paths if p['from_table'] == 'people'] == [[]]
    assert {p['case_role']['role'] for p in paths if p.get('case_role')} == {'manager', 'mentor'}
    graph = {'entity_types': [target], 'event_definitions': [], 'attribution_paths': paths,
             'relationships': references, 'data_dictionary': dd}
    _, all_scopes = make_evidence(graph)
    scopes = all_scopes[entity]
    assert {item['role'] for item in scopes.values()} == {'manager', 'mentor'}
    assert {item['step']['right_table'] for item in scopes.values()} == {'assignments'}
    case = {'entity_type_id': entity, 'table': 'people', 'columns': ['id'], 'population': population}
    with closing(sqlite3.connect(db)) as connection:
        for scope in scopes.values():
            report = validate_population({'es_version': 6, 'case': case, 'case_selection': scope,
                'process_view': {'process_information': {'case_scope': scope}}}, database=db)
            assert report['contract_status'] == report['live_status'] == 'pass'
            row, = connection.execute('WITH ' + population_cte(case, scope) + ' SELECT case_id FROM entity_cases')
            assert json.loads(row[0])[2] == [['integer', 10 if scope['role'] == 'manager' else 20]]


def test_previous_index_version_requires_rebuild(typed_work, tmp_path):
    """PURPOSE: Check that old indexed selectors cannot silently be reused.
    INPUT: Copy of the fixture index marked with the previous format. OUTPUT: Version rejection.
    """
    database, eeg = typed_work
    index = tmp_path/'legacy.sqlite'
    index.write_bytes(eeg.index.path.read_bytes())
    with closing(sqlite3.connect(index)) as connection, connection:
        metadata = json.loads(connection.execute('SELECT body FROM metadata WHERE id=1').fetchone()[0])
        assert metadata['index_version'] == INDEX_VERSION
        metadata['index_version'] = 'eeg-index-v14-integrated-provisional'
        connection.execute('UPDATE metadata SET body=? WHERE id=1', (json.dumps(metadata).encode(),))
    with pytest.raises(ValueError, match='indexed_eeg_snapshot_mismatch'):
        with EEGStore(index, eeg.index.snapshot_id).open(database):
            pytest.fail('Legacy index was accepted')


def test_previous_snapshot_and_execution_cache_are_stale(typed_work, tmp_path):
    """PURPOSE: Verify the public snapshot and runtime cache invalidation boundaries.
    INPUT: Current fixture, previous graph version and a saved legacy execution receipt.
    OUTPUT: Prior snapshot requires a rebuild; prior execution cannot satisfy the current ESpec.
    """
    database, eeg = typed_work
    saved = tmp_path/'previous'
    save_eeg(eeg, saved)
    graph = read(saved/'eeg.json')
    graph['schema_graph_version'] = 8
    write(saved/'eeg.json', graph)
    manifest = read(saved/'snapshot.json')
    manifest['eeg_sha256'] = value_digest(graph)
    write(saved/'snapshot.json', manifest)
    with pytest.raises(ValueError, match='rebuild the snapshot from its source database and dictionary'):
        prepare_eeg(database, tmp_path/'dictionary.json', snapshot=saved)

    event = next(e for e in eeg.graph['event_definitions'] if e['source_kind'] == 'row_activity')
    closure = bind_existing_definitions(database, eeg, {event['id']})
    es = build_extraction_specification(closure)
    fresh = execution_validation(database, es)
    assert fresh['passed'] and reusable_execution(database, es, fresh) == fresh
    assert reusable_execution(database, es, {**fresh, 'execution_key': 'execution_legacy'}) is None
