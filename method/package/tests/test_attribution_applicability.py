"""Read-only construction and extraction of documented role populations."""

from contextlib import closing
import json
import sqlite3

from examples.run import ExampleClient
from nl2eventlog.runtime import prepare_eeg
from nl2eventlog.step1_understand.eeg_configuration import DbuConfig
from nl2eventlog.step2_retrieve_and_interpret.bind_selection import structural_view
from nl2eventlog.step2_retrieve_and_interpret.catalog import load_case
from nl2eventlog.step3_execute.extraction import extract, prepare_extraction


def test_documented_applicability_reaches_sql_and_preserves_broad_path(tmp_path):
    """PURPOSE: Run scoped and unscoped choices through the normal graph, index, PI and SQL contracts.
    INPUT: Two documented permit reasons and one unrelated enum with the same observed partition.
    OUTPUT: Both scopes use the same FK, exclude complementary rows, and preserve the broad path.
    """
    database, dictionary = tmp_path/'permits.sqlite', tmp_path/'dictionary.json'
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.executescript("""
            CREATE TABLE permits (id INTEGER PRIMARY KEY);
            CREATE TABLE assessments (id INTEGER PRIMARY KEY, permit_id INTEGER NOT NULL REFERENCES permits(id),
                basis TEXT NOT NULL, color TEXT NOT NULL, assessed_at TEXT NOT NULL);
            INSERT INTO permits VALUES (1), (2);
            INSERT INTO assessments VALUES (11,1,'E','green','2026-02-01 09:00:00'),
              (12,1,'R','orange','2026-02-01 10:00:00'), (13,2,'E','green','2026-02-02 14:00:00');
        """)
    dictionary.write_text(json.dumps({
        'permits': {'description': 'One row per permit. The ID identifies the permit.',
                    'columns': {'id': {'description': 'Unique permit identifier.'}}},
        'assessments': {'description': 'One assessment for an extension or a revocation.',
                        'columns': {
                            'id': {'description': 'Unique assessment identifier.'},
                            'permit_id': {'description': 'Permit assessed in this row.'},
                            'basis': {'description': 'Purpose for assessment. E: Extension. R: Revocation.'},
                            'color': {'description': 'Display color. green: Green. orange: Orange.'},
                            'assessed_at': {'description': 'Actual permit assessment time.'},
                        }},
    }))
    class AssessmentClient(ExampleClient):
        """Provide the independently authored assessment clock judgment."""
        def create(self, **request):
            """PURPOSE: Cite the assessment clock. INPUT: Existing semantic request. OUTPUT: Fixture completion."""
            from types import SimpleNamespace
            if request['response_format']['json_schema']['name'] != 'column_activity_semantics':
                return super().create(**request)
            reply = dict(status='supported', activity_name='Permit assessed', occurrence='supported',
                         time_role='business_occurrence', reason='This clock times the assessment itself.',
                         citations=[{'evidence_id': 'C:assessments.assessed_at',
                                     'quote': 'Actual permit assessment time.'}])
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(reply)))])
    config = DbuConfig(repair=False, semantic_signatures=False)
    eeg = prepare_eeg(database, dictionary, config=config, cache=tmp_path/'cache', build_client=AssessmentClient())
    permit = next(et['id'] for et in eeg.graph['entity_types']
                  if any(m['table']=='permits' for m in (et.get('population') or {}).get('maps', [])))
    definition = next(ed['id'] for ed in eeg.graph['event_definitions']
                      if ed['source_table']=='assessments' and ed['timestamp_columns']==['assessed_at'] and ed['alpha']['kind']=='column')
    with eeg.index.open(database) as lookup:
        projection, evidence, scopes, _ = load_case(lookup, permit)
    card, = [ed for ed in evidence['events'] if ed['id'] == definition]
    all_paths = {item['id']: item for item in card['paths']}
    broad, = [identifier for identifier, item in all_paths.items() if not item.get('applicability')]
    variants = {item['applicability']['label']: identifier for identifier, item in all_paths.items()
                if item.get('applicability')}
    assert set(variants) == {'Extension', 'Revocation'}
    assert {all_paths[path]['applicability']['condition']['column'] for path in variants.values()} == {'basis'}

    def bind(*paths):
        """PURPOSE: Select path IDs from the same indexed Case. INPUT: Path IDs. OUTPUT: View and issues."""
        plan = {'selection_status': 'selected', 'case_et_id': permit, 'case_scope_id': '',
                'events': [{'event_definition_id': definition, 'path_id': path} for path in paths]}
        return structural_view(evidence, scopes, plan, 'explicit')

    def events(*paths):
        """PURPOSE: Execute PI through deterministic extraction. INPUT: Selected paths. OUTPUT: Observed source IDs."""
        view, issues = bind(*paths)
        assert not issues
        intent = {'objective': 'Trace assessments', 'case_intent': 'permit',
                  'activity_intent': 'assessment', 'activity_mode': 'explicit'}
        closure = prepare_extraction(database, eeg.index, {'status': 'bound',
            'pi': view['process_information'], 'binding': {
                'projection': projection, 'view': view, 'question': 'Show the selected permit assessments.',
                'intent': intent, 'index_snapshot_id': eeg.index.snapshot_id,
                'database_fingerprint': eeg.graph['database_fingerprint']}})
        assert closure['status'] == 'ready', closure
        result = extract(database, closure)
        assert result['status'] == 'accepted', result.get('diagnostic')
        return sorted(json.loads(row['source_record_id'])[0] for row in result['rows'])

    assert events(broad) == [11, 12, 13]
    assert events(variants['Extension']) == [11, 13]
    assert events(variants['Revocation']) == [12]
    _, conflicts = bind(broad, variants['Extension'])
    assert {row['kind'] for row in conflicts} == {'overlapping_attribution_applicability'}


def test_stale_dictionary_tables_and_columns_do_not_create_scope():
    """PURPOSE: Ignore declared business scopes on retired tables and missing columns.
    INPUT: Stale public DD and an independent SQLite physical inventory. OUTPUT: No scope and no SQL error.
    """
    from nl2eventlog.common.data_dictionary import normalize_dictionary
    from nl2eventlog.step1_understand.scope_attribution import documented_populations

    stale = {'description': 'One assessment for an extension or a revocation.',
             'columns': {'basis': {'description': 'Purpose for assessment. E: Extension. R: Revocation.'}}}
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.execute('CREATE TABLE active (id INTEGER PRIMARY KEY)')
        result = documented_populations(conn, normalize_dictionary({'retired': stale, 'active': stale}),
                                        {('active', 'id')})
    assert result == {}
