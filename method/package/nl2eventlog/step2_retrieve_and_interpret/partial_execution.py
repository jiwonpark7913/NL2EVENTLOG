"""Publish independently executable event selections with explicit omissions."""

import re

# The frozen PI has a Case scope and independent event relations. Its schema
# cannot bind a Case filter to the occurrence of another selected activity.
_CASE_RESTRICTION = re.compile(
    r'\b(?:for each|for every|for all|per)\s+[^.!?;,]{1,80}\b(?:that|which|whose)\s'
    r'|\b(?:only|restrict(?:ed)?)\s+(?:to|cases?|include|show|keep|return|where|when|if)\b'
    r'|^\s*(?:when|if|provided that)\s+[^.!?;]+,'
    r'|\b(?:between\s+\d{4}-\d{2}-\d{2}|during\s+(?:the\s+)?(?:last|past|previous|first)\s+\d+)\b',
    re.IGNORECASE,
)
_ACTIVITY_DEPENDENCY = re.compile(
    r'\b(?:how long|elapsed time|time difference|duration between|reconcil\w*|'
    r'only if|only when|require both|must (?:both|co-occur)|'
    r'(?:match|pair)\s+[^.!?;,]{1,55}\s+(?:with|to)\s+[^.!?;,]{1,55})\b',
    re.IGNORECASE,
)


def shared_blocker(question, selection):
    """PURPOSE: Fail closed on common constraints that cannot be projected onto independent event branches.
    INPUT: Original request and fixed Case/scope selection with any typed common constraints.
    OUTPUT: A whole-request blocker code, or None for the current independent-relation PI contract.
    """
    if selection.get('global_filters') or (
            not selection['case_scope_id'] and _CASE_RESTRICTION.search(question)):
        return 'unresolved_common_scope_or_filter'
    if selection.get('activity_dependencies') or _ACTIVITY_DEPENDENCY.search(question):
        return 'unresolved_required_activity_dependency'
    return None


def independent_selection(question, selection, provisional, proposals=(), decisions=()):
    """PURPOSE: Separate verified ED–Path choices from unverified activity-local dependencies.
    INPUT: Proposed PI with the original Case/scope, issued unresolved candidates and paired S2 audits.
    OUTPUT: An executable selection or the original stop, plus omission and gate diagnostics.
    """
    selected_pending = set(selection['provisional_events'])
    pending = {row['id']: row for row in provisional if row['id'] in selected_pending}
    omissions = [
        {'candidate_id': row['id'], 'kind': row['kind'], 'source_table': row['source_table'],
         'activity': row['label'], 'reason': row['missing']}
        for row in pending.values()
    ]
    affected = {row.get('event_definition_id') for row in pending.values()
                if row['kind'] == 'attribution'}
    for proposal, decision in zip(proposals, decisions, strict=True):
        if decision['status'] != 'rejected':
            continue
        existing = proposal['existing_event_id']
        omissions.append({'candidate_id': existing or None, 'kind': 'supplementation',
                          'activity': proposal['activity'], 'source_table': proposal['table'],
                          'clock': proposal['clock'], 'route': proposal['route'], 'reason': decision['reason']})
        if existing:
            affected.add(existing)
    kept = []
    for pair in selection['events']:
        if pair['event_definition_id'] in affected:
            omissions.append({**pair, 'kind': 'coupled_attribution',
                              'reason': 'unresolved_attribution_of_same_event_definition'})
        else:
            kept.append(pair)
    diagnostic = {'original_reason': selection['reason'], 'omitted_activities': omissions,
                  'retained_pairs': kept, 'blocker': None}
    if selected_pending != pending.keys() or not omissions:
        diagnostic['blocker'] = 'unclassified_interpretation_failure'
    elif not kept:
        diagnostic['blocker'] = 'no_independent_verified_events'
    else:
        diagnostic['blocker'] = shared_blocker(question, selection)
    if diagnostic['blocker']:
        return selection, diagnostic
    bound = {key: value for key, value in selection.items() if key != 'provisional_events'}
    return {**bound, 'selection_status': 'selected', 'reason': '', 'events': kept}, diagnostic


def publish_partial(outcome):
    """PURPOSE: Distinguish an accepted subset from a complete extraction or failed subset validation.
    INPUT: Terminal Step 3 outcome with optional omission diagnostics. OUTPUT: Terminal result and status.
    """
    if outcome['status'] == 'accepted' and outcome.get('partial_interpretation'):
        return {**outcome, 'status': 'partial', 'reason': 'unresolved_activities_excluded'}
    return outcome
