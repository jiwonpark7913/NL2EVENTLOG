"""Keep independently validated event relations after a localized execution failure."""

from collections import defaultdict
from copy import deepcopy
import json

from nl2eventlog.step2_retrieve_and_interpret.partial_execution import publish_partial, shared_blocker
from nl2eventlog.step3_execute.extraction import extract, prepare_extraction

_IDENTITY_CONFLICT = 'Event identity conflicts: '


def localized_failures(outcome):
    """PURPOSE: Map a whole failed execution to EDs only when the existing evidence localizes every hard failure.
    INPUT: Stage 3 receipt and its original ESpec. OUTPUT: ED-to-reason map or an empty map for a shared/unknown failure.
    """
    if outcome.get('reason') == 'invalid_attribution_union':
        failures = outcome.get('structural') or {}
        if failures and all(proof.get('status') == 'invalid_path_union' for proof in failures.values()):
            return dict.fromkeys(failures, 'invalid_attribution_union')
    es = outcome.get('es') or {}
    report = outcome.get('execution_review', {}).get('report', {})
    rules = es.get('event_rules', [])
    checks = [check for check in report.get('checks', []) if check['status'] == 'fail']
    if checks and all(check['check'] in {'live_keys', 'live_attribution'} for check in checks):
        rule_events = {rule['id']: rule['source_event_definition_id'] for rule in rules}
        affected = {}
        for check in checks:
            ids = set(check['evidence_ids'])
            if not ids or not ids <= rule_events.keys():
                return {}
            affected.update(dict.fromkeys((rule_events[key] for key in ids), check['failure_code']))
        return affected
    if report.get('failure_codes') != ['sql_execution_failed']:
        return {}
    issues = report.get('execution', {}).get('issues', [])
    if len(issues) != 1:
        return {}
    error = issues[0].get('evidence', {}).get('error', '')
    if not error.startswith(_IDENTITY_CONFLICT):
        return {}
    groups = defaultdict(set)
    for rule in rules:
        source = es['event_sources'][rule['source_id']]
        if discriminator := rule.get('physical_occurrence_discriminator'):
            groups[source['table'], discriminator].add(rule['source_event_definition_id'])
    affected = set()
    try:
        conflicts = json.loads(error.removeprefix(_IDENTITY_CONFLICT))
        for conflict in conflicts:
            if conflict['case_count'] != 1:
                return {}
            table, _, discriminator = json.loads(conflict['event_id'])
            group = groups[table, discriminator]
            if len(group) < 2:
                return {}
            affected.update(group)
    except (KeyError, TypeError, ValueError):
        return {}
    return dict.fromkeys(affected, 'same_case_event_identity_conflict')


def complete_interpretation(database, index, interpretation, *, partial_execution=False, observed_failure=None):
    """PURPOSE: Execute unchanged validators; retry once only after an evidenced Activity-local failure.
    INPUT: Fixed bound PI, SQLite/index, policy, optional identical-input saved validation receipt.
    OUTPUT: Full or partial log with diagnostics, or the original whole-request failure.
    """
    if observed_failure is None:
        first = extract(database, prepare_extraction(database, index, interpretation))
    else:
        first = observed_failure
    if not partial_execution or interpretation['status'] != 'bound' or first['status'] == 'accepted':
        return publish_partial(first)
    affected = localized_failures(first)
    if not affected:
        return first
    selection = interpretation['proposed_pi']
    context = interpretation['binding']
    diagnostic = deepcopy(interpretation.get('partial_interpretation') or {
        'original_reason': first['reason'], 'omitted_activities': [], 'blocker': None,
    })
    kept = []
    for pair in selection['events']:
        event_id = pair['event_definition_id']
        if event_id in affected:
            diagnostic['omitted_activities'].append(
                {**pair, 'kind': 'execution_validation', 'reason': affected[event_id]})
        else:
            kept.append(pair)
    diagnostic['retained_pairs'] = kept
    diagnostic['initial_execution_failure'] = first['reason']
    diagnostic['blocker'] = shared_blocker(context['question'], selection)
    if not kept or len(kept) == len(selection['events']) or diagnostic['blocker']:
        diagnostic['blocker'] = diagnostic['blocker'] or 'no_independent_verified_events'
        return {**first, 'partial_interpretation': diagnostic}
    view = deepcopy(context['view'])
    pi = view['process_information']
    paths = {ed: path_ids for ed, path_ids in pi['verified_attribution_paths'].items() if ed not in affected}
    pi.update(selected_event_definition_ids=sorted(paths), verified_attribution_paths=paths)
    view['event_definitions'] = sorted(paths)
    revised = {**interpretation, 'pi': pi, 'proposed_pi': {**selection, 'events': kept},
               'binding': {**context, 'view': view}, 'partial_interpretation': diagnostic}
    retry = extract(database, prepare_extraction(database, index, revised))
    if retry['status'] == 'accepted':
        return publish_partial(retry)
    diagnostic['blocker'] = 'retained_events_failed_validation'
    diagnostic['retry_failure'] = retry['reason']
    return {**first, 'partial_interpretation': diagnostic}
