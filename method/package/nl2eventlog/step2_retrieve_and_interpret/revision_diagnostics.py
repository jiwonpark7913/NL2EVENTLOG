"""Summarize deterministic failure evidence without exporting physical row identifiers."""

from nl2eventlog.step3_execute.extraction import extract, prepare_extraction

STRUCTURAL_CODES = {
    'unavailable_event_attribution', 'unavailable_case', 'unavailable_population_scope',
    'overlapping_attribution_applicability',
}


def validate_bind_and_extract(database, index, interpretation):
    """PURPOSE: Execute a single fixed interpretation and summarize failures.
    INPUT: DB, verified index and Step 2 outcome. OUTPUT: Execution receipt and bounded diagnostics.
    """
    closure = prepare_extraction(database, index, interpretation)
    result = extract(database, closure)
    if result['status'] == 'accepted':
        return result, None
    stage = ('structural_validation' if interpretation['status'] != 'bound' else
             'dependency_binding' if closure['status'] != 'ready' else
             'sql_validation' if result.get('execution_review') else 'espec_construction')
    reason = result.get('reason')
    proposed = interpretation.get('proposed_pi') or {}
    structural = result.get('structural') or []
    exact = [issue for issue in structural if issue.get('kind') in STRUCTURAL_CODES
             ] if isinstance(structural, list) else []
    union = structural if reason == 'conflicting_attribution_union' and isinstance(structural, dict) else {}
    union = {ed: proof for ed, proof in union.items() if proof.get('status') == 'cross_path_case_conflict'}
    report = ((result.get('execution_review') or {}).get('report') or {})
    issues = (report.get('execution') or {}).get('issues', [])
    conflict = next((issue['evidence']['conflict_diagnostics'] for issue in issues
                     if issue.get('evidence', {}).get('conflict_diagnostics')), {})
    code = ('competing_event_definitions' if conflict.get('competing_eds') else
            'event_identity_conflict' if conflict else
            exact[0]['kind'] if exact and len(exact) == len(structural) and
            len({issue['kind'] for issue in exact}) == 1 else reason)
    eds = sorted(set(union) | set(conflict.get('competing_eds', ())) |
                 {issue['event'] for issue in exact if issue.get('event')})
    selections = [item for item in proposed.get('events', []) if item['event_definition_id'] in eds]
    probes = [probe['connection'] for probe in report.get('live_probes', {}).values()
              if isinstance(probe.get('connection'), dict)]
    measured = [probe for probe in probes if probe.get('event_rows') is not None]
    return result, {
        'failure_stage': stage, 'error_type': code, 'violated_constraint': reason,
        'affected_case': proposed.get('case_et_id'),
        'affected_event_definitions': eds,
        'affected_paths': sorted({item['path_id'] for item in selections}),
        'conflicting_selections': selections[:20],
        'candidate_event_count': sum(probe['event_rows'] for probe in measured) if measured else None,
        'unmatched_event_count': (
            sum(probe['event_rows'] - probe['linked_events'] for probe in measured)
            if measured and all('linked_events' in probe for probe in measured) else None),
        'multiple_case_mapping_count': conflict.get('multiple_case_occurrences',
            sum(proof['multiple_case_occurrences'] for proof in union.values()) if union else None),
        'conflicting_event_identity_count': conflict.get('identity_conflicts'),
        'repeated_mapping_pair_count': sum(proof['repeated_pairs'] for proof in union.values()) if union else None,
        'join_fanout_by_probe': [probe['raw_join_rows'] - probe['event_case_pairs']
                                for probe in measured if {'raw_join_rows', 'event_case_pairs'} <= probe.keys()][:20],
        'affected_role_ids': sorted({issue['role'] for issue in exact if issue.get('role')}),
        'evidence_codes': sorted({issue['code'] for issue in issues if issue.get('code')}),
        'sql_attempted': any(issue.get('code') in {'sql_execution_failed', 'database_execution_failed'}
                             for issue in issues) or bool(conflict),
    }
