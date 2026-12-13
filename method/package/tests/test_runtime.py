"""Exercise the installed method contracts without contacting a provider."""

from contextlib import closing
from copy import deepcopy
import json
import sqlite3
from types import SimpleNamespace

import pytest

from examples.run import EXPLICIT, IMPLICIT, ExampleClient, ExampleEncoder, demo
from nl2eventlog.__main__ import main
from nl2eventlog.common.artifacts import digest, read, value_digest, write
from nl2eventlog.evaluation.scoring import evaluate
from nl2eventlog.runtime import HAIKU, prepare_eeg, save_eeg
from nl2eventlog.step1_understand.eeg_configuration import DbuConfig
from nl2eventlog.step2_retrieve_and_interpret.activity_case_evidence import case_mode
from nl2eventlog.step2_retrieve_and_interpret.runtime import interpret
from nl2eventlog.step2_retrieve_and_interpret.serialize_role_payloads import restore_payload
from nl2eventlog.step3_execute.compile_event_log_sql import compile_es
from nl2eventlog.step3_execute.extraction import build_extraction_specification, extract, prepare_extraction


@pytest.fixture
def example(tmp_path):
    """PURPOSE: Construct and reuse a small EEG. INPUT: Scratch path. OUTPUT: Example artifact directory."""
    directory = tmp_path/'demo'
    demo(directory)
    return directory


def test_case_routing_and_complete_event_delivery(example):
    """PURPOSE: Check role wires and role-preserving graph lookup. INPUT: Both request receipts. OUTPUT: Assertions."""
    explicit, implicit = [read(example/qid/'receipt.json') for qid in ('explicit', 'implicit')]
    assert explicit['activity_aware_case']['case_mode'] == 'explicit'
    assert not explicit['activity_aware_case']['applied']
    assert implicit['activity_aware_case']['case_mode'] == 'implicit'
    assert explicit['retrieval'] == implicit['retrieval']
    for value in (explicit, implicit):
        assert [call['role'] for call in value['calls']] == ['minimal_intent', 'case_choice', 'event_choices']
        intent, case, event = (call['prompt']['user'] for call in value['calls'])
        assert '"eeg_summary"' in intent
        assert '"related_events"' in case
        assert '"activity_case_evidence"' not in case
        assert '"related_events"' not in event
        assert value['activity_aware_case']['added_event_role_profiles']
        assert {row['role'] for row in value['selected_attribution']} == {'sender', 'receiver'}
    for field in ('pi', 'sql', 'rows'):
        assert explicit['outcome'][field] == implicit['outcome'][field]
    assert case_mode('Create an event log per depot.', {'case_intent': ''})[0] == 'explicit'
    assert case_mode('How long does dispatch take?', {'case_intent': ''})[0] == 'uncertain'


def test_independent_stage_calls_are_deterministic(example):
    """PURPOSE: Test frozen PI and ESpec through independent APIs. INPUT: Example EEG and request. OUTPUT: Repeat equality."""
    database = example/'source.sqlite'
    eeg = prepare_eeg(database, example/'dictionary.json', snapshot=example/'eeg')
    bound = interpret(database, IMPLICIT, index=eeg.index, client=ExampleClient(), model=HAIKU,
                      encoder=ExampleEncoder())['outcome']
    assert bound['status'] == 'bound'
    closure = prepare_extraction(database, eeg.index, bound)
    assert closure['status'] == 'ready'
    reloaded = prepare_eeg(database, example/'dictionary.json', snapshot=example/'eeg')
    replay = prepare_extraction(database, reloaded.index, bound)
    assert replay['binding'] == closure['binding']
    first, second = build_extraction_specification(closure), build_extraction_specification(replay)
    assert first == second and first['status'] == 'accepted'
    sql = compile_es(first)
    output = extract(database, closure, first)
    replayed = extract(database, replay, second)
    assert sql == compile_es(second) == output['sql'] == replayed['sql']
    assert output['rows'] == replayed['rows'] == read(example/'implicit/receipt.json')['outcome']['rows']
    with pytest.raises(ValueError, match='differs'):
        extract(database, closure, {**first, 'id': 'changed'})


class CarrierSelectionClient(ExampleClient):
    """Script cited construction semantics and normal or provisional candidate selection."""

    def __init__(self, selection='canonical'):
        """PURPOSE: Configure offline carrier responses. INPUT: Canonical, provisional event or provisional Case.
        OUTPUT: SDK-shaped client with the chosen selection behavior.
        """
        super().__init__()
        self.selection = selection

    def create(self, **kwargs):
        """PURPOSE: Replay evidence-specific replies through the released role schemas.
        INPUT: Model request and offered handles. OUTPUT: Structured reply or an assertion on unexpected roles.
        """
        role = kwargs['response_format']['json_schema']['name']
        if role not in {'carrier_evidence', 'minimal_intent', 'case_choice', 'event_choices'}:
            return super().create(**kwargs)
        body = kwargs['messages'][-1]['content']
        payload = json.loads(body.split('\n', 1)[1].rsplit('\n', 1)[0] if body.startswith('<runtime_data>') else body)
        if '$pool' in payload:
            payload = restore_payload(payload)
        if role == 'carrier_evidence':
            decisions = []
            if payload['task'] == 'carrier_value_semantics':
                candidate = next(item for item in payload['candidates'] if item['raw_value'] == 'B')
                evidence_id = next(item for item in candidate['evidence_ids']
                                   if 'system records B' in payload['evidence'][item])
                decisions.append(dict(id=candidate['id'], decision='supported', label='Calibration complete',
                                      evidence_ids=[evidence_id]))
            reply = {'decisions': decisions}
        elif role == 'minimal_intent':
            reply = {'objective': 'Examine handling jobs', 'case_intent': 'Handling Job',
                     'activity_intent': 'Job completion', 'activity_mode': 'explicit'}
        elif role == 'case_choice':
            cards = payload['provisional_cases'] if self.selection == 'case' else payload['cases']
            if self.selection == 'case':
                selected = next(card['choice'] for card in cards if card['source_table'] == 'opaque')
            else:
                selected = next(card['choices'][0]['choice'] for card in cards if card['name'] == 'Handling Job')
            reply = {'choice': selected}
        else:
            event = next(card for card in payload['events'] if card['activity'] == 'Calibration completed')
            choices = [event['choices'][0]['choice']]
            if self.selection == 'event':
                card = next(item for item in payload['provisional_events']
                            if item['kind'] == 'carrier_pair' and item['value'] == 'C'
                            and item['clock'] == ['finished_at'])
                assert card['missing'] == 'carrier_value_semantics_unresolved'
                choices.append(card['choice'])
            reply = {'choices': choices}
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps(reply), refusal=None), finish_reason='stop')],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15))


def test_only_canonical_carrier_knowledge_executes(tmp_path):
    """PURPOSE: Verify carrier construction and fail-closed selection through the public runtime.
    INPUT: Synthetic jobs with one cited model meaning, one unresolved value and an unidentified Case.
    OUTPUT: An executable canonical ED/AP and terminal unresolved results for the provisional selections.
    """
    database, dictionary = tmp_path/'source.sqlite', tmp_path/'dd.json'
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.executescript("""
            CREATE TABLE jobs(job_id TEXT PRIMARY KEY NOT NULL, job_code TEXT NOT NULL,
                              started_at TEXT, finished_at TEXT);
            INSERT INTO jobs VALUES ('a','A','2025-01-01 10:00:00','2025-01-01 10:10:00'),
                                    ('b','B','2025-01-01 11:00:00','2025-01-01 11:10:00'),
                                    ('c','C','2025-01-01 12:00:00','2025-01-01 12:10:00');
            CREATE TABLE opaque(id TEXT PRIMARY KEY NOT NULL);
            INSERT INTO opaque VALUES ('opaque-1');
        """)
    write(dictionary, {'name': 'Fixture Jobs', 'tables': [{
        'table': 'jobs', 'definition': 'Ground handling work orders and completion records.',
        'columns': [{'name': 'job_id', 'definition': 'Handling job identifier.'},
                    {'name': 'job_code',
                     'definition': ('Work type code. When calibration is completed, the system records B. '
                                    'When lubrication is completed, the system records C.'),
                     'code_meanings': {'A': 'Inspection'}},
                    {'name': 'started_at', 'definition': 'Actual job start time.'},
                    {'name': 'finished_at', 'definition': 'Actual job completion time.'}]}]})
    config = DbuConfig(repair=False, semantic_signatures=False, global_ot_review=False, pairwise_identity_llm=False)
    eeg = prepare_eeg(database, dictionary, build_client=CarrierSelectionClient(), config=config, cache=tmp_path/'cache')
    save_eeg(eeg, tmp_path/'eeg')
    eeg = prepare_eeg(database, dictionary, snapshot=tmp_path/'eeg')
    original_graph, original_index = value_digest(eeg.graph), digest(eeg.index.path)
    definitions = {ed['id']: ed for ed in eeg.graph['event_definitions'] if ed['extraction_status'] == 'executable'}
    assert {'Inspection completed', 'Calibration started', 'Calibration completed'} <= {
        ed['activity_label'] for ed in definitions.values()}
    pending = {row['candidate_id']: row for row in eeg.graph['unresolved_event_evidence']['pairs'] if row['value'] == 'C'}
    assert len(pending) == 2 and not pending.keys() & definitions.keys()
    assert all(row['raw_clock_validated'] and row['value_semantics_status'] == 'unresolved' for row in pending.values())

    request = 'Extract calibration completion for each handling job.'
    receipt = interpret(database, request, index=eeg.index, client=CarrierSelectionClient(), model=HAIKU)
    expected_roles = ['minimal_intent', 'case_choice', 'event_choices']
    assert [call['role'] for call in receipt['calls']] == expected_roles
    bound = receipt['outcome']
    closure = prepare_extraction(database, eeg.index, bound)
    assert closure['status'] == 'ready'
    definitions_in_closure = closure['binding']['graph']['event_definitions']
    assert len(definitions_in_closure) == 1 and definitions_in_closure[0]['id'] in definitions
    paths = {row['id']: row for row in eeg.graph['attribution_paths']}
    assert closure['binding']['graph']['attribution_paths']
    for path in closure['binding']['graph']['attribution_paths']:
        assert path == paths[path['id']]
    assert [row['activity'] for row in extract(database, closure)['rows']] == ['Calibration completed']

    forged = deepcopy(bound)
    forged['binding']['resolved'] = True
    identifier, = forged['pi']['selected_event_definition_ids']
    forged['binding']['view']['process_information']['verified_attribution_paths'][identifier] = ['AP:local']
    projection = forged['binding']['projection']
    source = next(path for path in projection['attribution_paths'] if path['id'] in paths
                  and path['event_definition_id'] == identifier)
    projection['attribution_paths'].append({**source, 'id': 'AP:local'})
    assert prepare_extraction(database, eeg.index, forged)['reason'] == 'missing_execution_dependencies'

    for selection, question, roles in (
        ('event', request + " Include completed jobs where job_code = 'C'.", expected_roles),
        ('event', 'Extract calibration and lubrication completion for each handling job.', expected_roles),
        ('case', 'Extract job completions for each opaque record.', expected_roles[:2]),
    ):
        receipt = interpret(database, question, index=eeg.index, client=CarrierSelectionClient(selection), model=HAIKU)
        assert [call['role'] for call in receipt['calls']] == roles
        outcome = receipt['outcome']
        assert outcome == {'status': 'unresolved', 'reason': f'unresolved_{selection}_candidate',
                           'rows': [], 'sql': None, 'pi': None}
        assert prepare_extraction(database, eeg.index, outcome) == outcome
        if selection == 'case':
            partial_enabled = interpret(database, question, index=eeg.index, client=CarrierSelectionClient(selection),
                                        model=HAIKU, partial_execution=True)
            assert [call['role'] for call in partial_enabled['calls']] == roles
            assert partial_enabled['outcome'] == outcome
            assert 'partial_interpretation' not in partial_enabled
        if selection == 'event':
            assert receipt['provisional_selection']['events']
            selected, = receipt['provisional_selection']['provisional_events']
            assert selected in pending
    assert value_digest(eeg.graph) == original_graph and digest(eeg.index.path) == original_index


def test_cli_build_and_reuse(tmp_path, monkeypatch):
    """PURPOSE: Test the normal CLI with an offline provider. INPUT: Example DB/DD and output paths. OUTPUT: Persisted CSV."""
    from contextlib import nullcontext
    from examples.run import FIXTURE, make_database

    client = ExampleClient()
    monkeypatch.setattr('nl2eventlog.__main__.open_client', lambda *args: nullcontext(client))
    database = tmp_path/'source.sqlite'
    make_database(database)
    dictionary = tmp_path/'dd.json'
    dictionary.write_bytes((FIXTURE/'dictionary.json').read_bytes())
    base = ['--database', str(database), '--dictionary', str(dictionary)]
    eeg, output = tmp_path/'eeg', tmp_path/'run'
    assert main(['build', *base, '--cache', str(tmp_path/'cache'), '--output', str(eeg)]) == 0
    before = len(client.roles)
    monkeypatch.setattr('nl2eventlog.runtime.local_semantic_encoder',
                        lambda: (ExampleEncoder(), {'status': 'available'}))
    assert main(['extract', *base, '--eeg', str(eeg), '--output', str(output), '--question', EXPLICIT]) == 0
    assert client.roles[before:] == ['minimal_intent', 'case_choice', 'event_choices']
    assert len((output/'event_log.csv').read_text().splitlines()) == 5
    other = prepare_eeg(database, dictionary, build_client=client, cache=tmp_path/'cache')
    assert other.identity['origin'] == 'disk_hit'
    assert other.identity['index_sha256'] == read(eeg/'snapshot.json')['index_sha256']
    (eeg/'index.sqlite').write_bytes(b'corrupt')
    with pytest.raises(ValueError, match='differs'):
        prepare_eeg(database, dictionary, snapshot=eeg)


def test_evaluation_separates_unjudged_labels_and_missing_runs(example):
    """PURPOSE: Preserve denominators and semantic uncertainty. INPUT: Gold, partial cohort, and accepted output. OUTPUT: Scores."""
    gold = example/'gold.json'
    receipt = read(example/'explicit/receipt.json')
    both = {'explicit': receipt, 'implicit': read(example/'implicit/receipt.json')}
    result = evaluate(example/'source.sqlite', gold, both)
    assert result['metrics']['extraction_micro']['tp'] == 8
    assert result['metrics']['event_log_accuracy']['value'] == 1
    assert result['metrics']['event_log_micro']['f1'] == 1
    gold_source = read(gold)
    gold_source['queries'][0]['activity_reviews'] = []
    write(gold, gold_source)
    result = evaluate(example/'source.sqlite', gold, {'explicit': receipt})
    assert result['metrics']['completion_rate']['value'] == .5
    assert result['queries'][0]['event_log']['joint'] == 'unresolved'
    assert result['metrics']['event_log_micro']['tp'] == 0
    assert result['metrics']['extraction_micro']['recall'] == .5
    assert result['metrics']['event_log_possible_micro']['tp'] == 4
    assert result['metrics']['wrong_acceptance_rate']['unresolved'] == 1


def test_saved_log_cannot_claim_other_clock(example):
    """PURPOSE: Require physical source proof before Activity credit. INPUT: Corrupted witness coordinate. OUTPUT: Zero TPs."""
    receipt = read(example/'explicit/receipt.json')
    for row in receipt['outcome']['rows']:
        row['source_record_id'] = '[999]'
    result = evaluate(example/'source.sqlite', example/'gold.json', {'explicit': receipt})
    assert result['queries'][0]['extraction']['true_positive'] == 0
    assert result['queries'][0]['event_log']['lower']['tp'] == 0
    assert result['metrics']['wrong_acceptance_rate']['matched'] == 1


def test_local_client_accepts_empty_optional_key(monkeypatch):
    """PURPOSE: Keep an unkeyed local server usable from the example environment.
    INPUT: Empty optional local key and an endpoint. OUTPUT: SDK is configured without making requests.
    """
    from nl2eventlog.models import open_client

    monkeypatch.setenv('NL2EVENTLOG_LOCAL_API_KEY', '')
    monkeypatch.setenv('NL2EVENTLOG_LOCAL_BASE_URL', 'http://127.0.0.1:8011/v1')
    with open_client('fixture-local', 'local') as client:
        assert str(client.base_url) == 'http://127.0.0.1:8011/v1/'


@pytest.mark.parametrize('resource', ['row_budget', 'vm_step_budget'])
def test_validation_budget_is_an_incomplete_proof(example, monkeypatch, resource):
    """PURPOSE: Report an exhausted live probe without classifying the data as invalid.
    INPUT: An otherwise valid saved EEG and a simulated row or VM-step boundary.
    OUTPUT: Unpublished extraction with a typed budget reason and preserved key validation.
    """
    from nl2eventlog.common import validate_extraction_contract as validation
    from nl2eventlog.step3_execute.retrieve_extraction_bindings import ProbeBudgetExceeded

    def limited(*_args, **_kwargs):
        """PURPOSE: Simulate an operational cap. INPUT: Live probe parameters. OUTPUT: Typed incomplete proof."""
        raise ProbeBudgetExceeded(resource)

    database = example/'source.sqlite'
    eeg = prepare_eeg(database, example/'dictionary.json', snapshot=example/'eeg')
    interpretation = interpret(database, IMPLICIT, index=eeg.index, client=ExampleClient(),
                               model=HAIKU, encoder=ExampleEncoder())['outcome']
    closure = prepare_extraction(database, eeg.index, interpretation)
    monkeypatch.setattr(validation, '_rule_probe', limited)
    outcome = extract(database, closure)
    assert outcome['status'] == 'failed' and outcome['reason'] == 'validation_budget_exhausted'
    assert not outcome['rows']
    report = outcome['execution_review']['report']
    assert set(report['probe_budget_exhausted'].values()) == {resource}
    assert not report['failure_codes']
    checks = {check['check']: check for check in report['checks']}
    assert checks['live_keys']['status'] == 'pass'
    assert checks['live_attribution']['status'] == 'unknown'
    assert checks['sql_execution']['status'] == 'not_run'


def test_native_publication_does_not_expose_incomplete_directory(example, tmp_path, monkeypatch):
    """PURPOSE: Reproduce and guard against a half-written native release.
    INPUT: A normal native result and an injected EEG snapshot write error.
    OUTPUT: Exception without publishing any target directory or incomplete files.
    """
    from nl2eventlog import runtime
    db = example / 'source.sqlite'
    eeg = prepare_eeg(db, example / 'dictionary.json', snapshot=example / 'eeg')
    destination = tmp_path / 'broken-publication'

    def write_then_fail(eeg, directory):
        """PURPOSE: Inject a failure after initial filesystem writes.
        INPUT: Prepared EEG and scratch artifact directory. OUTPUT: Raised I/O error.
        """
        directory.mkdir()
        (directory / 'incomplete').touch()
        raise OSError('synthetic failure after opening the output')

    monkeypatch.setattr(runtime, 'save_eeg', write_then_fail)
    with pytest.raises(OSError, match='synthetic failure'):
        runtime.save_release(read(example / 'explicit/receipt.json'), destination, eeg)
    assert not destination.exists()
