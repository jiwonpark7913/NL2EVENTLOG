"""Execute the development factorial over one immutable public EEG."""

from copy import deepcopy
from time import perf_counter
from types import SimpleNamespace

from nl2eventlog.common.artifacts import digest, value_digest
from nl2eventlog.common.schema_metadata import database_fingerprint
from nl2eventlog.runtime import interpret_prepared, release_public_path
from nl2eventlog.step2_retrieve_and_interpret.revision import prepare_repair, revise_once
from nl2eventlog.step2_retrieve_and_interpret.revision_diagnostics import validate_bind_and_extract

VARIANTS = {
    'V0': (False, True, False),
    'V1': (False, False, False),
    'V2': (False, True, True),
    'V3': (False, False, True),
    'V4': (True, True, False),
    'V5': (True, False, False),
    'V6': (True, False, True),
    'V7': (True, True, True),
}


class ModelResponses:
    """Share successful SDK responses with the same request, binding and snapshot."""

    def __init__(self, eeg_identity, model_identity, transport=None, saved=None):
        """PURPOSE: Pin public replay dependencies and attach an optional native transport.
        INPUT: EEG identity, registered provider settings and saved SDK replies. OUTPUT: Per-request client.
        """
        self.dependencies = {'eeg': eeg_identity, 'provider': model_identity}
        self.transport = transport
        self.saved = {} if saved is None else saved
        self.ledger = []
        self.binding = None
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def record_binding(self, binding):
        """PURPOSE: Attach canonical offers to the next call only. INPUT: Offer map. OUTPUT: Pending binding."""
        self.binding = binding

    def create(self, **wire):
        """PURPOSE: Dispatch or replay an exact SDK request. INPUT: Effective SDK arguments. OUTPUT: SDK response."""
        binding, self.binding = self.binding, None
        role = wire['response_format']['json_schema']['name']
        if role != 'minimal_intent' and binding is None:
            raise ValueError('candidate_binding_unavailable')
        fingerprint = value_digest({'dependencies': self.dependencies, 'wire': wire,
                                    'binding': binding, 'issued_order': list(binding) if binding else []})
        entry = {'role': role, 'fingerprint': fingerprint, 'status': 'started'}
        self.ledger.append(entry)
        start = perf_counter()
        try:
            if fingerprint in self.saved:
                entry['status'] = 'reused'
                return deepcopy(self.saved[fingerprint])
            if self.transport is None:
                entry['status'] = 'not_run'
                raise LookupError('exact_response_unavailable')
            reply = self.transport(**wire)
            message = reply.choices[0].message
            entry['status'] = 'completed'
            if getattr(reply.choices[0], 'finish_reason', None) == 'stop' and not getattr(message, 'refusal', None):
                self.saved[fingerprint] = deepcopy(reply)
            return reply
        except Exception as error:
            if entry['status'] != 'not_run':
                entry.update(status='infrastructure_failure', error_type=type(error).__name__)
            raise
        finally:
            entry['seconds'] = perf_counter() - start


def execution_status(outcome, ledger):
    """PURPOSE: Separate extraction failure, infrastructure and missing runs.
    INPUT: Terminal Step 3 and transport receipts. OUTPUT: Common evaluator status.
    """
    statuses = {entry['status'] for entry in ledger}
    if 'not_run' in statuses:
        return 'not_run'
    if 'infrastructure_failure' in statuses or outcome.get('reason') in {
            'database_snapshot_changed', 'pi_token_estimator_unavailable',
            'pi_input_token_budget_exhausted', 'pi_call_budget_exhausted'}:
        return 'infrastructure_failure'
    if outcome['status'] in {'accepted', 'unresolved'}:
        return outcome['status']
    return 'extraction_failure'


def compare_request(database, question, *, eeg, model, responses, encoder=None):
    """PURPOSE: Execute both Case modes with optional one-shot revision and emit all eight variants.
    INPUT: Public DB, original request, identical EEG and registered SDK transport. OUTPUT: Paired receipts.
    """
    database = release_public_path(database)
    if (database_fingerprint(database) != eeg.identity['database_fingerprint']
            or digest(database) != eeg.identity['database_sha256']
            or responses.dependencies['eeg'] != eeg.identity):
        raise ValueError('Comparison inputs differ from the prepared EEG')
    initial, revisions = {}, {}
    for top2 in (False, True):
        started, offset = perf_counter(), len(responses.ledger)
        interpretation = interpret_prepared(database, question, eeg=eeg, client=responses,
                                            model=model, encoder=encoder, top2=top2)
        stage2 = interpretation['outcome']
        outcome, diagnostics = validate_bind_and_extract(database, eeg.index, stage2)
        ledger = responses.ledger[offset:]
        base = initial[top2] = {**interpretation, 'request': question, 'eeg_identity': eeg.identity,
                                'interpretation': {k: v for k, v in stage2.items() if k != 'binding'},
                                'process_interpretation': stage2.get('pi'), 'outcome': outcome,
                                'diagnostics': diagnostics, 'transport': ledger,
                                'elapsed_seconds': perf_counter() - started,
                                'execution_status': execution_status(outcome, ledger)}
        plan = prepare_repair(database, eeg, question, base)
        receipt = {key: plan[key] for key in ('eligible', 'reason', 'failure_type')}
        receipt.update(applied=False, usage=[], transport=[],
                       trigger_stage=(diagnostics or {}).get('failure_stage'))
        revised = revisions[top2] = {**base, 'revision': receipt}
        if not plan['eligible']:
            continue

        def native_once(**wire):
            """PURPOSE: Invoke the registered no-retry transport for one repair attempt."""
            responses.record_binding({'case_handles': plan['case_handles'], 'event_handles': plan['event_handles'],
                                      'fixed_case': plan['fixed_case'], 'retained': sorted(plan['retained'])})
            return responses.create(**wire)

        repair_started, repair_offset = perf_counter(), len(responses.ledger)
        repair, usage = revise_once(database, eeg, plan, native_once, model)
        attempted, _ = validate_bind_and_extract(database, eeg.index, repair)
        repair_ledger = responses.ledger[repair_offset:]
        receipt.update(usage=usage, transport=repair_ledger, proposed_pi=repair.get('proposed_pi'),
                       raw_response=repair.get('raw_response'), change_reason=repair.get('change_reason'),
                       outcome_status=execution_status(attempted, repair_ledger), outcome_reason=attempted.get('reason'))
        revised['elapsed_seconds'] = base['elapsed_seconds'] + perf_counter() - repair_started
        revised['usage'] = [*base['usage'], *usage]
        if attempted['status'] == 'accepted':
            original_case = base.get('case')
            selected_case = {key: repair['proposed_pi'][key] for key in ('case_et_id', 'case_scope_id', 'selection_status')}
            revised.update(outcome=attempted, process_interpretation=repair['pi'], execution_status='accepted',
                           interpretation={k: v for k, v in repair.items() if k not in {'binding', 'raw_response'}},
                           initial_case=original_case, case=selected_case)
            receipt['applied'] = True
        elif receipt['outcome_status'] in {'not_run', 'infrastructure_failure'}:
            revised['execution_status'] = receipt['outcome_status']

    result = {}
    for variant, (top2, verification, revision) in VARIANTS.items():
        run = (revisions if revision else initial)[top2]
        result[variant] = {**run, 'variant': variant, 'verification': {
            'enabled': verification, 'policy': 'recovery.3', 'triggered': 0,
            'changes': 0, 'correct_changes': 0, 'incorrect_changes': 0, 'tokens': 0, 'cost_usd': '0'}}
    return result
