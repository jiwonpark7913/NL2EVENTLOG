"""Regress complete value/clock evaluation after model admission of a carrier."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

from examples.run import ExampleClient as ScriptedClient

from nl2eventlog.step1_understand.pipeline import build_evidence_graph
from nl2eventlog.step1_understand.review_uncertain_event_definitions import apply_review_decision


class CarrierClient(ScriptedClient):
    """Provide grounded model decisions with the same call contract as the live client."""

    def create(self, **kwargs):
        """PURPOSE: Simulate carrier admission and value interpretation.
        INPUT: Bound metadata requests. OUTPUT: Structured citations, including a deliberately bad one.
        """
        if kwargs['response_format']['json_schema']['name'] != 'carrier_evidence':
            return super().create(**kwargs)
        self.calls.append(kwargs)
        payload = json.loads(kwargs['messages'][1]['content'].split('\n', 1)[1].rsplit('\n', 1)[0])
        decisions = []
        for candidate in payload['candidates']:
            identifier = candidate['id']
            evidence_id = candidate['evidence_ids'][0]
            if payload['task'] == 'event_encoding_identification':
                decision = 'carrier' if candidate['column'] == 'job_code' else 'attribute'
                label, quote = '', payload['evidence'][evidence_id]
            elif payload['task'] == 'carrier_value_semantics':
                decision, (label, quote) = 'supported', {
                    'A': ('inspection', 'A for inspection'),
                    'B': ('calibration', 'B for calibration'),
                    'C': ('guessed meaning', 'C for guessed meaning'),
                }[candidate['raw_value']]
            else:
                continue
            reply = {'id': identifier, 'decision': decision}
            if payload['task'] == 'carrier_value_semantics':
                reply['label'] = label
            reply['evidence_ids'] = [key for key in candidate['evidence_ids']
                                     if quote in payload['evidence'][key]]
            if not reply['evidence_ids']:
                reply['evidence_ids'] = ['unoffered']
            decisions.append(reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps({'decisions': decisions}), refusal=None))], usage=None)


def test_model_carrier_enters_every_value_and_clock(tmp_path):
    """PURPOSE: Test staged interpretation without a provider call.
    INPUT: Three observed codes, two actual clocks, one recording clock, an attribute code domain.
    OUTPUT: Nine auditable pairs, two unresolved meanings for the uncited code, and four typed EDs.
    """
    database = tmp_path / 'work.sqlite'
    dictionary = tmp_path / 'data_dictionary.json'
    with closing(sqlite3.connect(database)) as db, db:
        db.executescript("""
            CREATE TABLE work(job_id INTEGER PRIMARY KEY, job_code TEXT, aircraft_type TEXT,
                              started_at TEXT, finished_at TEXT, posted_at TEXT);
            INSERT INTO work VALUES
                (1, 'A', 'W', '2025-01-01 10:00:00', '2025-01-01 10:10:00', '2025-01-01 10:20:00'),
                (2, 'B', 'N', '2025-01-01 11:00:00', '2025-01-01 11:10:00', '2025-01-01 11:20:00'),
                (3, 'C', 'N', '2025-01-01 12:00:00', '2025-01-01 12:10:00', '2025-01-01 12:20:00');
        """)
    dictionary.write_text(json.dumps({'work': {'columns': {
        'job_code': {'description': 'Codes include A for inspection and B for calibration. C has no description.'},
        'aircraft_type': {'description': 'Aircraft classification.',
                          'code_meanings': {'W': 'widebody', 'N': 'narrowbody'}},
        'started_at': {'description': 'Actual job start time.'},
        'finished_at': {'description': 'Actual job completion time.'},
        'posted_at': {'description': 'Time the record was posted to the system.'},
    }}}))
    graph = build_evidence_graph(database, dictionary, llm=CarrierClient()).data
    matrix = graph['carrier_timestamp_matrix']
    assert {r['carrier'] for r in matrix} == {'job_code'}
    assert {(r['value'], tuple(r['clock'])) for r in matrix} == {
        (value, (clock,)) for value in 'ABC' for clock in ('started_at', 'finished_at', 'posted_at')}
    assert {r['status'] for r in matrix if r['clock'] == ['posted_at']} == {'excluded'}
    assert {r['status'] for r in matrix if r['value'] == 'C' and r['clock'] != ['posted_at']} == {'unresolved'}
    assert {b['alpha']['name'] for b in graph['bindings'] if b['alpha']['kind'] == 'value'} == {
        'inspection started', 'inspection completed', 'calibration started', 'calibration completed'}


def test_table_review_cannot_delete_a_protected_partition_candidate(tmp_path):
    """PURPOSE: Prevent table review from bypassing partition proof.
    INPUT: A validated candidate and an attempted deletion of its protected ID. OUTPUT: Preserved ED and audit.
    """
    binding = {'id': 'broad'}
    operation = {'operation': 'delete', 'target_definition_id': 'broad', 'citations': []}
    context = {'protected_definition_ids': ['broad'], 'table': {'name': 'work'},
               'existing_definitions': [binding], 'timestamps': [], 'evidence': []}
    decision = {'patch': {'confidence': 'high', 'operations': [operation], 'time_role_revisions': []},
                'context': context, 'audit': {}}
    result, status = apply_review_decision([binding], SimpleNamespace(name='work'), {},
                                          decision, [], {}, tmp_path / 'unused')
    assert result == [binding] and status == 'confirmed_unchanged'
    assert decision['audit']['application']['ignored_protected_operations'] == [operation]


def test_missing_description_retains_meaning_from_linked_codebook(tmp_path):
    """PURPOSE: Preserve code semantics that remain publicly documented after prose removal.
    INPUT: One declared codebook FK, an observed code and an unlabeled source column in public DD.
    OUTPUT: Meaning grounded in the verified codebook row before construction of both actual phases.
    """
    database = tmp_path / 'work.sqlite'
    dictionary = tmp_path / 'data_dictionary.json'
    with closing(sqlite3.connect(database)) as db, db:
        db.executescript("""
            CREATE TABLE codebook(code TEXT PRIMARY KEY, label TEXT);
            CREATE TABLE work(job_id INTEGER PRIMARY KEY, job_code TEXT REFERENCES codebook(code),
                              started_at TEXT, finished_at TEXT);
            INSERT INTO codebook VALUES ('Z', 'Calibration');
            INSERT INTO work VALUES (1, 'Z', '2025-01-01 10:00:00', '2025-01-01 10:10:00');
        """)
    dictionary.write_text(json.dumps({'work': {'columns': {
        'job_code': {'description': 'Code for the actual work activity.'},
        'started_at': {'description': 'Actual job start time.'},
        'finished_at': {'description': 'Actual job completion time.'},
    }}}))
    graph = build_evidence_graph(database, dictionary, llm=CarrierClient()).data
    specialized = [b for b in graph['bindings'] if b['alpha']['kind'] == 'value']
    assert {b['alpha']['name'] for b in specialized} == {'Calibration started', 'Calibration completed'}
    assert all(any(ref['kind'] == 'verified_code_table_row' for ref in b['activity_semantics']['evidence'])
               for b in specialized)


def test_invalid_carrier_reply_does_not_erase_another_candidate():
    """PURPOSE: Preserve a valid semantic decision beside an invalid independent reply.
    INPUT: Two offered candidates and one malformed or ungrounded decision. OUTPUT: Only the supported peer.
    """
    from nl2eventlog.step1_understand.interpret_carrier_evidence import _review

    def respond(**request):
        """PURPOSE: Return one cited claim and one unknown identifier. INPUT: SDK request. OUTPUT: Local response."""
        payload = json.loads(request['messages'][1]['content'].split('\n', 1)[1].rsplit('\n', 1)[0])
        one, two = payload['candidates']
        result = {'decisions': [
            {'id': one['id'], 'decision': 'carrier', 'evidence_ids': one['evidence_ids']},
            {'id': two['id'], 'decision': 'carrier', 'evidence_ids': ['not-offered']},
        ]}
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(result)))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=respond)))
    candidates = [{'id': 'action', 'evidence_ids': ['a']}, {'id': 'status', 'evidence_ids': ['b']}]
    resolved = _review('event_encoding_identification', candidates,
                       {'a': 'Code for the business action.', 'b': 'State of the row.'},
                       {'table': 'fixture'}, client, 'gpt-4o-mini', None, [])
    assert set(resolved) == {'action'}
    assert resolved['action']['citations'] == [{'evidence_id': 'a', 'quote': 'Code for the business action.'}]


def test_represented_carrier_uses_the_code_clock_contract():
    """PURPOSE: Admit actual represented codes while excluding planned-only or incompletely documented domains.
    INPUT: Bounded coded reports, a represented clock and several conflicting alternatives.
    OUTPUT: Admission only for the fully documented domain with an actual occurrence.
    """
    from nl2eventlog.step1_understand.interpret_event_definitions import represented_carrier

    profile = {'distinct_count': 2, 'frequent_values': [{'value': 'D7'}, {'value': 'E9'}]}
    unit = {'ts_id': 't', 'semantic_role': 'unknown', 'role_status': 'unresolved'}
    clocks = {'t': {'id': 'clock', 'definition': 'Time reported by the record.'}}

    def check(text, observations=profile, times=clocks):
        """PURPOSE: Exercise standalone evidence proof. INPUT: Public code and clock prose. OUTPUT: Admission status."""
        return represented_carrier('notices', 'class_code', {'id': 'code', 'definition': text},
                                   observations, [unit], times)

    assert check('D7 = actual departure; E9 = estimated departure.')
    assert not check('D7 = planned departure; E9 = estimated departure.')
    assert not check('D7 = actual; E9 = estimated.')
    assert not check('D7 = actual timestamp; E9 = estimated timestamp.')
    assert not check('D7 = actual departure.')
    assert not check('D7 = actual departure; E9 = estimated departure.',
                     times={'t': {'id': 'clock', 'definition': 'Time when the database row was stored.'}})


def test_carrier_action_label_may_omit_grammar_but_keep_its_phase_and_polarity():
    """PURPOSE: Accept a concise DD-grounded trigger and reject changed meanings.
    INPUT: One code-bearing occurrence span. OUTPUT: The authentic span for the equivalent label only.
    """
    from nl2eventlog.step1_understand.interpret_carrier_evidence import supported_value_citations

    spans = [{'evidence_id': 'c', 'quote': 'Once the inspection is completed, the system records X4.'}]
    assert supported_value_citations('X4', 'Inspection complete', spans) == spans
    assert not supported_value_citations('X4', 'Inspection started', spans)
    assert not supported_value_citations('X5', 'Inspection complete', spans)
    negated = [{'evidence_id': 'c', 'quote': 'If an inspection is not completed, the system records X4.'}]
    assert not supported_value_citations('X4', 'Inspection completed', negated)


def test_documented_prose_maps_elliptical_values_and_retained_transition():
    """PURPOSE: Admit explicit code prose and a genuine lifecycle transaction only.
    INPUT: Coordinated code list, append-only transaction metadata and scalar clock. OUTPUT: Distinct code and clock evidence.
    """
    from nl2eventlog.step1_understand.carrier_timestamp_binding import carrier_clock_relationship
    from nl2eventlog.step1_understand.resolve_activity_meanings import deterministic_meanings, occurrence_evidence

    report={'id':'C:journal.kind','definition':
            'Output report category: U is an item report, P an interim batch report, F a final batch report. '
            'reported_at is submission; posted_at is successful system posting.'}
    assert deterministic_meanings(report,'P')['code_meaning']=='interim batch report'
    assert deterministic_meanings(report,'X')['status']=='unresolved'
    transition={'id':'C:journal.status','definition':'Local lifecycle transition status: CANCEL — Order cancelled.'}
    meaning=deterministic_meanings(transition,'CANCEL')
    assert meaning['code_meaning']=='Order cancelled'
    unit={'columns':['occurred_at'],'semantic_role':'business_occurrence','role_status':'supported',
          'confidence_basis':'explicit_dictionary'}
    clock={'id':'C:journal.occurred_at','definition':'Actual business time of the recorded transition, not its planned time.'}
    table={'row_grain':'One retained lifecycle transaction per order. The snapshot contains observed milestones.'}
    alpha={'kind':'value','column':'status','value':'CANCEL'}
    relation=carrier_clock_relationship(unit,clock,transition,alpha,meaning,{'support_count':1},table=table)
    assert relation['reason']=='documented_transition_journal_clock'
    assert occurrence_evidence({'alpha':alpha,'carrier_clock_relationship':relation},unit,table,transition)['status']=='supported'
    current_state={'row_grain':'One snapshot of the current state per order.'}
    relation=carrier_clock_relationship(unit,clock,transition,alpha,meaning,{'support_count':1},table=current_state)
    assert relation['status']=='unresolved'
