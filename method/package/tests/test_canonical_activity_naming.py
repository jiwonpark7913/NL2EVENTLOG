"""Deterministic tests for batched display-only naming."""

from copy import deepcopy
from dataclasses import replace
import json
from threading import Barrier
from types import SimpleNamespace

import pytest

from nl2eventlog.step1_understand.canonical_activity_naming import apply_canonical_names, review_canonical_names
from nl2eventlog.step1_understand.eeg_configuration import DbuConfig


def inputs():
    """PURPOSE: Represent two physical lifecycle clocks with distinct historical interpretations.
    INPUT: None. OUTPUT: Review inputs with one declared public action code.
    """
    rows = []
    for phase in ('issued','started'):
        eid = 'owner:'+phase
        rows.append({'id':eid,'table':'task','ts_id':'clock:'+phase,'extraction_status':'executable',
                     'activity_label':'Retrieve goods '+phase,'alpha':{'name':'Retrieve goods '+phase,
                       'kind':'value','column':'code','value':'G'},'canonical_source_ids':[eid,'old:'+phase],
                     'canonical_equivalent_source_ids':[eid],
                     'source_row_key':['id'],'documented_source_conditions':[],
                     'row_selection':{'kind':'equals','column':'code','value':'G'},
                     'activity_semantics':{'code_meaning':'Retrieve goods','status':'supported'},
                     'semantic_signature':{'description':'Retrieve goods '+phase,'temporal_role':phase}})
    old=[{'id':'old:'+phase,'activity_label':'Goods retrieval completed',
          'semantic_signature':{'description':'Historic physical pick claim','temporal_role':'completion'}}
         for phase in ('issued','started')]
    timestamps=[{'ts_id':'clock:'+phase,'table':'task','columns':[phase+'_at'],'source':'column'}
                for phase in ('issued','started')]
    dd={'tables':[{'id':'T:task','table':'task','definition':'One warehouse task attempt.'}],
        'columns':[{'id':'C:task.code','table':'task','column':'code','definition':'G means goods retrieval.'},
                   *[{'id':'C:task.'+phase+'_at','table':'task','column':phase+'_at',
                      'definition':'Actual task '+phase+' time.'} for phase in ('issued','started')]]}
    return rows,[*rows,*old],timestamps,dd,[],[]


def response(card):
    """PURPOSE: Model an evidence-linked semantic decision. INPUT: Exact naming card. OUTPUT: Provider response item."""
    phase = card['ed_id'].rsplit(':',1)[1]
    cite=['C:task.'+phase+'_at']
    return {'ed_id':card['ed_id'],'canonical_name':'Goods retrieval task '+phase,
            'business_definition':f'The warehouse goods retrieval task was {phase} at the recorded task time.',
            'status':'resolved','reason':'The time column records the task lifecycle stage.',
            'evidence_ids':cite,'semantic_features':['Task rather than goods movement'],
            'related_concepts':[],
            'candidate_judgments':[{'candidate_ref':key,'disposition':'other_stage' if item['candidate_id'].startswith('old:') else 'unresolved',
                'reason':'Historical claim checked against the task lifecycle timestamp.','evidence_ids':cite}
                for key,item in card['original_candidates'].items()]}


class Client:
    """Fixture exercising the exact request shape without a provider."""
    def __init__(self, action):
        """PURPOSE: Use a scripted response function. INPUT: Callback. OUTPUT: SDK-shaped client."""
        self.action=action
        self.calls=[]
        self.chat=SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        """PURPOSE: Capture one batch and respond to it. INPUT: SDK arguments. OUTPUT: Stub response."""
        packet=json.loads(request['messages'][-1]['content'])
        self.calls.append(packet)
        rows=self.action(packet,len(self.calls))
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({'results':rows})))],
                               usage=SimpleNamespace(prompt_tokens=100,completion_tokens=40))


def test_batch_retry_targets_only_invalid_names_and_cache_is_exact():
    """PURPOSE: Exercise sharing, targeted correction, cache hit and evidence invalidation.
    INPUT: Two related EDs and a missing first-pass output. OUTPUT: One small retry and a deterministic cache key.
    """
    data=inputs()
    config=DbuConfig()
    cache={}
    client=Client(lambda p,n:[response(card) for card in (p['events'][:1] if n==1 else p['events'])])
    result,audits=review_canonical_names(*data,config,llm=client,cache=cache)
    assert [len(call['events']) for call in client.calls]==[2,1]
    assert set(result['reviews'])=={'owner:issued','owner:started'}
    assert not result['unresolved'] and audits[0]['usage']['input_tokens']==200
    assert len(client.calls[0]['shared_evidence'])==len(set(client.calls[0]['shared_evidence']))
    _,cached=review_canonical_names(*data,config,llm=client,cache=cache)
    assert len(client.calls)==2 and cached[0]['cache_hit']
    data[3]['columns'][0]['definition']='G means retrieval of warehouse goods.'
    review_canonical_names(*data,config,llm=client,cache=cache)
    assert len(client.calls)==3


def test_rejected_stage_alias_is_never_published_and_physical_fields_stay_fixed():
    """PURPOSE: Reject a false synonym even with real evidence IDs. INPUT: Wrong phase alias. OUTPUT: Prior meaning and selector preserved."""
    data=inputs()

    def unsafe(packet, _):
        """PURPOSE: Supply a valid-shaped wrong synonym judgment. INPUT: Batch. OUTPUT: Invalid entries."""
        rows=[]
        for card in packet['events']:
            r=response(card)
            for judgement in r['candidate_judgments']:
                if judgement['disposition']=='other_stage':
                    judgement['disposition']='synonym'
            rows.append(r)
        return rows

    receipt,_=review_canonical_names(*data,DbuConfig(),llm=Client(unsafe))
    assert set(receipt['unresolved'].values())=={'unsupported_synonym_scope_or_lifecycle'}
    graph={'event_definitions':deepcopy(data[0]),'attribution_paths':[{'id':'AP:1','case_map':{'id':'map'}}]}
    graph['event_definitions'][0]['alternative_labels']=['Goods retrieval completed']
    baseline=deepcopy(graph)
    apply_canonical_names(graph,receipt)
    assert graph['event_definitions'][0]['alternative_labels']==[]
    assert graph['event_definitions'][0]['activity_label']==baseline['event_definitions'][0]['activity_label']
    assert graph['event_definitions'][0]['row_selection']==baseline['event_definitions'][0]['row_selection']
    assert graph['attribution_paths']==baseline['attribution_paths']


def test_independent_packets_overlap_and_publish_only_semantics():
    """PURPOSE: Prove scheduler concurrency and label-only publishing. INPUT: Two blocked mock requests. OUTPUT: Final names without physical changes."""
    barrier=Barrier(2)

    def concurrent(packet, _):
        """PURPOSE: Confirm a peer provider call can overlap. INPUT: Request packet. OUTPUT: Valid typed results."""
        barrier.wait(timeout=3)
        return [response(card) for card in packet['events']]

    data=inputs()
    config=replace(DbuConfig(),semantic_signature_batch_size=1,canonical_naming_workers=2)
    receipt,_=review_canonical_names(*data,config,llm=Client(concurrent))
    assert not receipt['unresolved']
    graph={'event_definitions':deepcopy(data[0]),'attribution_paths':[]}
    apply_canonical_names(graph,receipt)
    event=graph['event_definitions'][0]
    assert event['id']=='owner:issued'
    assert event['activity_label']=='Goods retrieval task issued'
    assert event['semantic_signature']['description']!=event['activity_label']
    assert event['source_row_key']==['id'] and event['alpha']['value']=='G'
    assert event['alternative_labels']==[]


def test_fresh_pipeline_applies_review_to_display_without_changing_paths(tmp_path):
    """PURPOSE: Exercise fresh Step 1 through native attribution and the model-facing card.
    INPUT: Seeded SQLite, independent DD and a bounded fixture client. OUTPUT: Identical paths and updated semantic fields.
    """
    import sqlite3

    from examples.run import ExampleClient
    from nl2eventlog.common.artifacts import write
    from nl2eventlog.step1_understand.pipeline import build_evidence_graph
    from nl2eventlog.step1_understand.project_runtime_evidence_graph import to_runtime_graph
    from nl2eventlog.step2_retrieve_and_interpret.activity_case_evidence import event_card

    db, dd=tmp_path/'activity.sqlite',tmp_path/'dd.json'
    with sqlite3.connect(db) as connection:
        connection.executescript("""
            CREATE TABLE work (id INTEGER PRIMARY KEY, code TEXT, started_at TEXT, finished_at TEXT);
            INSERT INTO work VALUES (1,'A','2025-10-01 01:00:00','2025-10-01 01:30:00'),
                                    (2,'B','2025-10-01 03:00:00','2025-10-01 03:30:00');
        """)
    write(dd, {'work':{'description':'One warehouse inspection or packing task per row.',
                       'columns':{'id':{'description':'Unique task identifier.'},
                                  'code':{'description':'Activity code identifying work type.',
                                          'code_meanings':{'A':'inspection','B':'packing'}},
                                  'started_at':{'description':'Actual work start time.'},
                                  'finished_at':{'description':'Actual work completion time.'}}}})

    class BuildClient(ExampleClient):
        """Reuse core fixture behavior and emit tested canonical display decisions."""
        def create(self, **request):
            """PURPOSE: Serve the new Step 1 role. INPUT: SDK request. OUTPUT: Local response."""
            role = request['response_format']['json_schema']['name']
            if role == 'column_activity_semantics':
                body = request['messages'][-1]['content']
                packet = json.loads(body.split('\n', 1)[1].rsplit('\n', 1)[0])
                column = packet['timestamp_unit']['columns'][0]
                ref = f'C:work.{column}'
                quote = next(item['text'] for item in packet['evidence'] if item['id'] == ref)
                decision = dict(status='supported', activity_name={
                    'started_at': 'Work started', 'finished_at': 'Work completed'}[column],
                    occurrence='supported', time_role='business_occurrence',
                    reason='The clock defines this phase of the work.',
                    citations=[{'evidence_id': ref, 'quote': quote}])
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                    content=json.dumps(decision)))], usage=None)
            if role != 'canonical_activity_naming':
                return super().create(**request)
            packet=json.loads(request['messages'][-1]['content'])
            results=[]
            for card in packet['events']:
                row=response(card)
                row['canonical_name']='Warehouse '+card['current_name'].lower()
                row['business_definition']='At this recorded time the warehouse task reached its documented lifecycle stage.'
                row['evidence_ids']=card['evidence_ids']
                for decision in row['candidate_judgments']:
                    decision['evidence_ids']=card['evidence_ids']
                    decision['disposition']='unresolved'
                results.append(row)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content=json.dumps({'results':results})))],usage=None)

    class FailedNamingClient(BuildClient):
        """Fail only the optional naming call during a full native build."""
        def create(self, **request):
            """PURPOSE: Isolate a provider error. INPUT: SDK request. OUTPUT: Fixture reply or naming timeout."""
            if request['response_format']['json_schema']['name']=='canonical_activity_naming':
                raise TimeoutError('fixture timeout')
            return super().create(**request)

    config=DbuConfig(repair=False,semantic_signatures=False)
    base=to_runtime_graph(build_evidence_graph(db,dd,replace(config,canonical_naming=False),BuildClient()),db)
    named=to_runtime_graph(build_evidence_graph(db,dd,config,BuildClient()),db)
    assert base['attribution_paths']==named['attribution_paths']
    assert base['event_entity_associations']==named['event_entity_associations']
    assert base['occurrence_ownership']==named['occurrence_ownership']
    assert [e['canonical_activity_id'] for e in base['event_definitions']]==[
           e['canonical_activity_id'] for e in named['event_definitions']]
    failed = to_runtime_graph(build_evidence_graph(db,dd,config,FailedNamingClient()),db)
    for field in ('attribution_paths', 'event_entity_associations', 'occurrence_ownership',
                  'occurrence_identity_rules'):
        assert failed[field] == base[field]
    physical = ('id', 'canonical_activity_id', 'extraction_status', 'row_selection', 'ts_id',
                'documented_source_conditions', 'occurrence_time_source')
    assert [[ed.get(key) for key in physical] for ed in failed['event_definitions']] == [
        [ed.get(key) for key in physical] for ed in base['event_definitions']]
    active = [ed for ed in failed['event_definitions'] if ed['extraction_status']=='executable']
    assert active and all(ed['activity_label'].strip() for ed in active)
    summary = failed['canonical_naming_summary']
    assert summary['named_executable_count'] == len(active)
    assert summary['unresolved'] and set(summary['unresolved'].values())=={'provider_error'}
    target=next(e for e in named['event_definitions'] if e['activity_label'].startswith('Warehouse '))
    assert event_card(target)['meaning'].startswith('At this recorded time')


def test_reviewed_equivalent_labels_are_reused_after_a_partial_batch_failure():
    """PURPOSE: Verify trusted alias promotion and per-ED cache reuse.
    INPUT: Same-scope cited alias and one unavailable peer. OUTPUT: Only the unresolved peer is requested later.
    """
    data=inputs()
    data[1][-2]['activity_label']='Warehouse picking task issued'
    data[0][0]['canonical_equivalent_source_ids'].append('old:issued')
    cache={}

    def initially_incomplete(packet, _):
        """PURPOSE: Return only the supported issuance interpretation. INPUT: Packet. OUTPUT: Subset."""
        rows=[]
        for card in packet['events']:
            if card['ed_id']!='owner:issued':
                continue
            item=response(card)
            for judgment in item['candidate_judgments']:
                if card['original_candidates'][judgment['candidate_ref']]['candidate_id']=='old:issued':
                    judgment['disposition']='synonym'
                    judgment['reason']='Same issuance, subject, and verified source scope.'
            rows.append(item)
        return rows

    prior,_=review_canonical_names(*data,DbuConfig(),llm=Client(initially_incomplete),cache=cache)
    assert set(prior['unresolved'])=={'owner:started'}
    next_client=Client(lambda packet,_:[response(card) for card in packet['events']])
    receipt,audits=review_canonical_names(*data,DbuConfig(),llm=next_client,cache=cache)
    assert [card['ed_id'] for card in next_client.calls[0]['events']]==['owner:started']
    assert audits[0]['cached_events']==1 and not receipt['unresolved']
    graph={'event_definitions':deepcopy(data[0])}
    apply_canonical_names(graph,receipt)
    assert graph['event_definitions'][0]['alternative_labels']==['Warehouse picking task issued']


def test_compared_clock_supports_only_a_related_concept():
    """PURPOSE: Preserve evidence authority within a naming batch.
    INPUT: Linked peer clock plus an ED-specific proof. OUTPUT: Related concept accepted, owner and alias citations fail closed.
    """
    from nl2eventlog.step1_understand.canonical_activity_naming import _check, plan_batches

    packets, _, _ = plan_batches(*inputs(), DbuConfig())
    own = packets[0]['events'][0]
    reference = 'C:task.started_at'
    decision = response(own)
    decision['related_concepts'] = [{'name':'Goods retrieval started', 'relationship':'related',
                                     'evidence_ids':['C:task.issued_at', reference]}]
    assert _check(decision,own) is None
    bad = deepcopy(decision)
    bad['evidence_ids'].append(reference)
    assert _check(bad,own)=='invalid_evidence_or_reason'
    bad = deepcopy(decision)
    bad['candidate_judgments'][0]['evidence_ids'].append(reference)
    assert _check(bad,own)=='invalid_evidence_or_reason'
    bad = deepcopy(decision)
    bad['related_concepts'][0]['relationship']='broader'
    assert _check(bad,own)=='invalid_evidence_or_reason'
    bad['related_concepts'][0].update(relationship='related', evidence_ids=[reference])
    assert _check(bad,own)=='invalid_evidence_or_reason'


@pytest.mark.parametrize(('failure', 'reason', 'calls'), [
    ('provider', 'provider_error', 1),
    ('timeout', 'provider_error', 1),
    ('spending_cap', 'provider_error', 1),
    ('token_budget', 'naming_batch_token_budget_exceeded', 0),
    ('missing_batch', 'missing_or_duplicate_response', 2),
    ('bad_schema', 'invalid_response_schema', 2),
    ('foreign_evidence', 'invalid_evidence_or_reason', 2),
    ('blank_name', 'unusable_name_or_definition', 2),
])
def test_failed_naming_always_returns_active_owner_names(failure, reason, calls):
    """PURPOSE: Cover bounded failure paths. INPUT: Failed batch, budget or validation. OUTPUT: Names for every owner."""
    class SpendingCapExceeded(RuntimeError):
        """Model rejection by a request-cost guard before provider dispatch."""

    def fail(packet, _):
        """PURPOSE: Force the named failure. INPUT: Exact packet. OUTPUT: Invalid data or simulated dispatch error."""
        errors = {'provider': RuntimeError, 'timeout': TimeoutError, 'spending_cap': SpendingCapExceeded}
        if failure in errors:
            raise errors[failure]('fixture rejection')
        if failure=='missing_batch':
            return []
        rows = [response(card) for card in packet['events']]
        for row in rows:
            if failure=='bad_schema':
                del row['business_definition']
            elif failure=='foreign_evidence':
                row['evidence_ids'] = ['foreign:evidence']
            elif failure=='blank_name':
                row['canonical_name'] = ' '
        return rows

    data = inputs()
    client = Client(fail)
    config = DbuConfig()
    if failure=='token_budget':
        config = replace(config,canonical_naming_input_budget=1)
    receipt, _ = review_canonical_names(*data,config,llm=client)
    assert len(client.calls)==calls
    assert receipt['unresolved']==dict.fromkeys((ed['id'] for ed in data[0]), reason)
    assert set(receipt['outputs'])==set(receipt['unresolved'])
    graph = {'event_definitions':deepcopy(data[0])}
    apply_canonical_names(graph,receipt)
    for ed in graph['event_definitions']:
        assert ed['extraction_status']=='executable'
        assert ed['activity_label']==ed['alpha']['name']==receipt['outputs'][ed['id']]['name']
        assert ed['activity_label'].strip()
        assert ed['semantic_signature']['naming_method']=='existing_name_preserved'
        assert ed['semantic_signature']['naming_semantic_status']=='resolved'


def test_semantically_unresolved_input_still_produces_a_scoped_source_label():
    """PURPOSE: Preserve verified occurrences with unclear names. INPUT: Unsupported historical labels. OUTPUT: Scoped source name."""
    data = inputs()
    ed = data[0][0]
    ed['activity_label'] = ed['alpha']['name'] = ''
    ed['alternative_labels'] = ['Goods retrieval completed']
    ed['canonical_equivalent_source_ids'].append('old:issued')
    ed['occurrence_time_source'] = {'columns':['payload'], 'json_path':'$.clock'}
    ed['canonical_verified_occurrence_count'] = 11
    ed['semantic_signature'] = {}

    def uncertain(packet, _):
        """PURPOSE: Supply well-formed unresolved judgments. INPUT: Packet. OUTPUT: Decisions with adequate citations."""
        rows = [response(card) for card in packet['events']]
        for row in rows:
            row.update(status='unresolved',canonical_name='',business_definition='')
        return rows

    receipt, _ = review_canonical_names(*data,DbuConfig(),llm=Client(uncertain))
    graph = {'event_definitions':deepcopy(data[0])}
    apply_canonical_names(graph,receipt)
    issued = graph['event_definitions'][0]
    assert issued['activity_label']=="task · payload · $.clock · code = 'G'"
    assert issued['alternative_labels']==[]
    assert issued['semantic_signature']['naming_method']=='deterministic_fallback'
    assert issued['semantic_signature']['naming_semantic_status']=='semantic_unresolved'
    assert issued['semantic_signature']['naming_business_definition'].startswith('Verified source occurrence')
    assert issued['canonical_verified_occurrence_count']==11
    assert issued['id']=='owner:issued' and issued['extraction_status']=='executable'


def test_grounded_candidate_and_clock_phase_supply_complementary_meaning():
    """PURPOSE: Combine compatible evidence, deduplicate and reject other stages. INPUT: Verified lineage. OUTPUT: Scoped name and facts."""
    data = inputs()
    ed = data[0][0]
    ed['activity_label'] = ed['alpha']['name'] = 'Event'
    ed['timestamp_pairing'] = {'status':'supported','phase':'issue'}
    ed['canonical_source_ids'].extend(['derived', 'duplicate'])
    ed['canonical_equivalent_source_ids'].extend(['old:issued', 'derived', 'duplicate'])
    ed['semantic_signature'] = {'description':'Event'}
    proof = {'status':'supported','occurrence_status':'supported',
             'citations':[{'evidence_id':'C:task.code','quote':'G selects a warehouse retrieval task.'}]}
    data[1][-2]['activity_semantics'] = deepcopy(proof)
    for identifier, label in [('derived', 'Goods retrieval task'), ('duplicate', 'goods retrieval task')]:
        data[1].append({'id':identifier,'activity_label':label,'activity_semantics':deepcopy(proof),
                        'semantic_signature':{'description':'The task identifies a retrieval assignment.'}})

    receipt, _ = review_canonical_names(*data,DbuConfig())
    graph = {'event_definitions':deepcopy(data[0])}
    apply_canonical_names(graph,receipt)
    issued = graph['event_definitions'][0]
    assert issued['activity_label']=='Goods retrieval task issued'
    signature = issued['semantic_signature']
    assert signature['naming_method']=='deterministic_fallback'
    assert signature['naming_semantic_status']=='resolved'
    assert signature['description']=='The task identifies a retrieval assignment.'
    assert len(signature['naming_historical_evidence'])==1
    assert signature['naming_historical_evidence'][0]['evidence_ids']==['C:task.code']
    assert not issued.get('alternative_labels')


def test_code_definition_and_clock_phase_supply_name_when_history_is_insufficient():
    """PURPOSE: Ground the final business label in verified typed semantics and clock evidence.
    INPUT: Raw code, documented code meaning and clock pairing. OUTPUT: Stable label with no provider.
    """
    data = inputs()
    ed = data[0][0]
    ed['activity_label'] = ed['alpha']['name'] = 'G'
    ed['timestamp_pairing'] = {'status':'supported','phase':'issue'}
    ed['activity_semantics'].update(occurrence_status='supported',
                                  citations=[{'evidence_id':'C:task.code','quote':'G means retrieval of goods.'}])
    receipt, _ = review_canonical_names(*data,DbuConfig())
    output = receipt['outputs'][ed['id']]
    assert output['name']=='Retrieve goods issued'
    assert output['method']=='deterministic_fallback'
    assert output['semantic_status']=='resolved'


def test_unexpected_naming_plan_failure_uses_existing_verified_names(monkeypatch):
    """PURPOSE: Isolate optional naming infrastructure failures. INPUT: Failed planner. OUTPUT: Complete audited fallback."""
    from nl2eventlog.step1_understand import canonical_activity_naming

    def broken(*_):
        """PURPOSE: Simulate planning exception. INPUT: Ignored plan inputs. OUTPUT: Runtime error."""
        raise RuntimeError('fixture naming planner failure')

    monkeypatch.setattr(canonical_activity_naming,'plan_batches',broken)
    data = inputs()
    receipt, audits = review_canonical_names(*data,DbuConfig())
    assert set(receipt['unresolved'].values())=={'naming_stage_error'}
    assert audits[0]['error_type']=='RuntimeError'
    assert len(receipt['outputs'])==len(data[0])
    assert all(output['method']=='existing_name_preserved' for output in receipt['outputs'].values())


def test_partial_batch_outputs_preserve_success_and_fallback_for_only_missing_ed():
    """PURPOSE: Keep an approved decision and a failed peer independently. INPUT: Missing peer after retry. OUTPUT: One approved, one preserved."""
    data = inputs()
    client = Client(lambda packet,_:[response(card) for card in packet['events'] if card['ed_id']=='owner:issued'])
    receipt, _ = review_canonical_names(*data,DbuConfig(),llm=client)
    graph = {'event_definitions':deepcopy(data[0])}
    apply_canonical_names(graph,receipt)
    assert receipt['unresolved']=={'owner:started':'missing_or_duplicate_response'}
    assert graph['event_definitions'][0]['activity_label']=='Goods retrieval task issued'
    assert graph['event_definitions'][1]['activity_label']=='Retrieve goods started'
    assert graph['canonical_naming_summary']['method_counts']=={'llm_validated':1,'existing_name_preserved':1}


def test_fallback_semantic_exception_still_returns_source_name(monkeypatch):
    """PURPOSE: Keep a name when deterministic meaning integration fails. INPUT: Resolver exception. OUTPUT: Source presentation."""
    from nl2eventlog.step1_understand import canonical_naming_fallback

    def broken(*_):
        """PURPOSE: Fail semantic integration. INPUT: Ignored evidence. OUTPUT: Simulated exception."""
        raise RuntimeError('fixture semantic error')

    monkeypatch.setattr(canonical_naming_fallback,'_semantic_presentation',broken)
    data = inputs()
    receipt, _ = review_canonical_names(*data,DbuConfig())
    graph = {'event_definitions':deepcopy(data[0])}
    apply_canonical_names(graph,receipt)
    assert graph['event_definitions'][0]['activity_label']=="task · issued_at · code = 'G'"
    assert graph['event_definitions'][0]['semantic_signature']['naming_semantic_status']=='semantic_unresolved'
    assert receipt['outputs']['owner:issued']['fallback_error']=='RuntimeError'


def test_broken_legacy_presentation_cannot_remove_executable_owner():
    """PURPOSE: Isolate failures in replayed names. INPUT: Incomplete old approved receipt. OUTPUT: Prior verified name and audit."""
    data = inputs()
    client = Client(lambda packet,_:[response(card) for card in packet['events']])
    receipt, _ = review_canonical_names(*data,DbuConfig(),llm=client)
    receipt.pop('outputs')
    receipt['reviews']['owner:issued']['evidence'] = {}
    graph = {'event_definitions':deepcopy(data[0])}
    apply_canonical_names(graph,receipt)
    assert graph['event_definitions'][0]['activity_label']=='Retrieve goods issued'
    assert graph['event_definitions'][1]['activity_label']=='Goods retrieval task started'
    assert graph['canonical_naming_summary']['unresolved']=={'owner:issued':'naming_publication_error:KeyError'}
