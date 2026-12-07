"""Sequential interpretation using Case and Event evidence from an indexed EEG."""

from time import perf_counter

from nl2eventlog.step2_retrieve_and_interpret.catalog import load_case, load_catalog
from nl2eventlog.step2_retrieve_and_interpret.event_evidence import event_payload, attach_path_reviews
from nl2eventlog.step2_retrieve_and_interpret.provisional_evidence import provisional_cases, provisional_events
from nl2eventlog.step2_retrieve_and_interpret.selector_choices import select_case, select_events
from nl2eventlog.common.llm_usage import DEFAULT_MODEL, MeteredClient
from nl2eventlog.common.runtime_input_contract import require_public_path
from nl2eventlog.common.local_semantic_embeddings import local_semantic_encoder
from nl2eventlog.eeg.eeg_store import EEGStore
from nl2eventlog.common.schema_metadata import database_fingerprint
from nl2eventlog.configuration import INTERPRETATION
from nl2eventlog.step2_retrieve_and_interpret.bind_selection import structural_view
from nl2eventlog.step2_retrieve_and_interpret.partial_execution import independent_selection
from nl2eventlog.step2_retrieve_and_interpret.execute_model_roles import PIRequestBudget, call_role
from nl2eventlog.step2_retrieve_and_interpret.activity_case_evidence import case_mode, compact_evidence


def interpret(database, question, *, index, client, model=DEFAULT_MODEL, encoder=None, top2=False, partial_execution=False):
    """PURPOSE: Interpret one public request and bind Case and Event choices to the EEG.
    INPUT: Public SQLite, request, verified Index, model client, optional encoder and partial policy.
    OUTPUT: Interpretation receipt with role calls and source-bound PI, or an explicit stopping status.
    """
    require_public_path(database)
    if not isinstance(index, EEGStore) or not question.strip():
        raise ValueError('A shared EEG index and original request are required')
    metered = MeteredClient(client)
    metered.pi_request_budget = PIRequestBudget(INTERPRETATION['max_calls'], INTERPRETATION['max_estimated_input_tokens'])
    metered.pi_active = True
    started, calls, stages = perf_counter(), [], {}

    def record_stage(key, value):
        """PURPOSE: Capture exact public stage results. INPUT: Stage key and result. OUTPUT: Local checkpoint."""
        stages[key] = value

    with index.open(database) as lookup:
        try:
            catalog, scopes = load_catalog(lookup)
            record_stage('case_catalog', catalog)
            intent, _ = call_role('minimal_intent', {'original_request': question}, metered, model,
                                  few_shot=False, payload_encoding='compact', audit_sink=calls)
            record_stage('intent', intent)
            mode, reason = case_mode(question, intent)
            trace = {'case_mode': mode, 'route': reason, 'applied': False}
            record_stage('activity_aware_case', trace)
            case_evidence = None
            if mode == 'implicit':
                evidence_start = perf_counter()
                case_evidence = compact_evidence(lookup, [card["id"] for card in catalog])
                trace['evidence_seconds'] = perf_counter() - evidence_start
                if case_evidence['event_catalog'] and encoder is None:
                    encoder, identity = local_semantic_encoder()
                    if encoder is None:
                        raise ValueError('Pinned CPU encoder unavailable: ' + str(identity['status']))
                    trace['encoder'] = identity
            pending = provisional_cases(lookup, intent['case_intent'])
            if pending:
                record_stage('case_candidate_retrieval', {'offered': [row['id'] for row in pending]})
            ranking = {}
            if top2:
                from nl2eventlog.step2_retrieve_and_interpret.top2 import has_unique_grouping
                ranking['rank_cases'] = not has_unique_grouping(question, catalog, lookup)
                record_stage('top2', {'ranked_case_call': ranking['rank_cases'], 'compared': False})
            case = select_case(question, intent, catalog, scopes, metered, model, calls, provisional=pending,
                               evidence=case_evidence, encoder=encoder, trace=trace, **ranking)
            candidates = case.pop('case_candidates', [])
            if candidates:
                record_stage('case_candidates', candidates)
            record_stage('case', case)
            target, scope = case['case_et_id'], case['case_scope_id']
            initial, projection, evidence = {**case, 'events': []}, {}, {'cases': [], 'events': []}
            if len(candidates) == 2:
                from nl2eventlog.step2_retrieve_and_interpret.top2 import select_across_cases
                stages['top2']['compared'] = True
                case, events, dependencies, payload, pending = select_across_cases(
                    lookup, question, intent, candidates, metered, model, calls)
                projection, evidence, scopes, retrieval = dependencies
                record_stage('case', case)
                initial = {**case, 'events': []}
            elif case['selection_status'] == 'selected' and target in scopes and (not scope or scope in scopes[target]):
                projection, evidence, scopes, retrieval = load_case(lookup, target)
                payload = attach_path_reviews(event_payload(question, intent, case, evidence, scopes), projection, target)
                pending = provisional_events(lookup, projection, target, question)
                record_stage('retrieval', retrieval)
                if pending:
                    record_stage('event_candidate_retrieval', {'offered': [row['id'] for row in pending]})
                events = select_events(payload, metered, model, calls, provisional=pending)
            if len(candidates) == 2 and projection:
                record_stage('retrieval', retrieval)
                if pending:
                    record_stage('event_candidate_retrieval', {'offered': [row['id'] for row in pending]})
            if projection:
                initial.update(events)
                if initial['selection_status'] == 'provisional':
                    selected_pending = set(initial['provisional_events'])
                    record_stage('provisional_selection', initial | {
                        'blocking_evidence': [{key: row[key] for key in ('id', 'kind', 'missing', 'source_table')}
                                              for row in pending if row['id'] in selected_pending]})
                selected = {(event['event_definition_id'],event['path_id']) for event in events['events']}
                record_stage('selected_attribution', [
                    {'event_definition_id':event['id'], 'path_id':path['id'],
                     'role':path['role'], 'role_evidence':path['role_evidence']}
                    for event in payload['events'] for path in event['paths']
                    if (event['id'],path['id']) in selected])
            if not projection:
                # structural_view only needs the ID/scope inventory for an early stop.
                scopes = {identifier: {key: None for key in options} for identifier, options in scopes.items()}
        except (ValueError, RuntimeError) as error:
            outcome = {'status': 'failed', 'reason': str(error), 'sql': None, 'rows': [], 'pi': None}
            return {**stages, 'initial': None, 'calls': calls, 'usage': metered.requests, 'outcome': outcome,
                    'elapsed_seconds': perf_counter() - started}
        record_stage('initial', initial)
        selection, partial = initial, None
        # A provisional Case has no chosen Case scope and cannot publish an independent subset.
        if partial_execution and 'provisional_events' in initial:
            selection, partial = independent_selection(question, initial, pending)
            record_stage('partial_interpretation', partial)
        if selection['selection_status'] == 'provisional':
            outcome = {'status': 'unresolved', 'reason': initial['reason'], 'rows': [], 'sql': None, 'pi': None}
        else:
            view, issues = structural_view(evidence, scopes, selection, intent['activity_mode'])
            outcome = {'status': 'unresolved', 'sql': None, 'rows': [], 'source_format': 'nl2eventlog_compiler_v1',
                       'proposed_pi': selection, 'pi': None, 'structural': issues}
            if issues:
                outcome['reason'] = 'unbound_selection'
            else:
                outcome.update(status='bound', pi=view['process_information'], binding={
                    'projection': projection, 'view': view, 'intent': intent, 'question': question,
                    'index_snapshot_id': index.snapshot_id,
                    'database_fingerprint': database_fingerprint(database)})

        if partial is not None:
            outcome['partial_interpretation'] = partial
        record_stage('outcome', outcome)
    return {**stages, 'calls': calls, 'usage': metered.requests, 'elapsed_seconds': perf_counter() - started}
