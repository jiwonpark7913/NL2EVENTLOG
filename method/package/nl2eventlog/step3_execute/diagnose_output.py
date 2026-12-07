"""Validate the extracted log against its fixed executable rules."""

from collections import Counter, defaultdict
from nl2eventlog.step3_execute.summarize_event_log_behavior import build_process_summary
from nl2eventlog.common.schema_metadata import stable_id
from nl2eventlog.common.timestamp_policy import EPOCH_UNITS, comparison_encoding
DEFAULT_LIMITS = dict(rounds=2, witness_queries=6, per_field=5, candidates=20, timeout_seconds=10)
OPERATIONS = {'path': 'replace_attribution_path', 'timestamp': 'replace_timestamp'}


def timestamp_signature(timestamp):
    """PURPOSE: Compare the physical clock selected by the PI with the compiled clock.
    INPUT: ESpec or EEG timestamp binding.
    OUTPUT: Physical projection identity and effective units. Timezone hints and profile labels are optional.
    """
    kind = timestamp.get('kind')
    encoding = comparison_encoding(timestamp)
    if kind in ('date_clock', 'date_compact_clock', 'compact_date_seconds'):
        return ('split', timestamp.get('date_column'),
                timestamp.get('clock_column') or timestamp.get('seconds_column'), encoding)
    source = 'column' if kind in ('direct', 'epoch_seconds', 'epoch_ms') else kind
    return (source, timestamp.get('column'), timestamp.get('json_path') if source == 'json_path' else None,
            EPOCH_UNITS.get(encoding, encoding))


def _path_signature(path):
    """PURPOSE: Identify the same directed physical joins despite extra profile fields.
    INPUT: Relationship path.
    OUTPUT: Canonical sequence retaining table, column and relationship IDs.
    """
    return [{k: e.get(k) for k in ('relationship_id', 'left_table', 'left_columns',
                                  'right_table', 'right_columns')} for e in path]


def diagnose(es, report, graph):
    """PURPOSE: Preserve failed/unknown checks and distinguish physical defects from process signals.
    INPUT: Fixed ES, unified validation and EEG. OUTPUT: Prioritized JSON findings with scoped rule IDs.
    """
    findings = []

    def record(check, severity, rules=(), kind=None, impact=0, **details):
        """PURPOSE: Construct a stable scoped finding. INPUT: Check and measured impact. OUTPUT: Appends one record."""
        scope = sorted(set(rules))
        findings.append(dict(id=stable_id('finding', [check, scope, kind]), check=check, severity=severity,
                             rules=scope, kind=kind, impact=impact, details=details))
    for check in report['checks']:
        if check['status'] == 'fail':
            kind = {'timestamp_binding':'timestamp', 'live_attribution':'path'}.get(check['check'])
            rules = check['evidence_ids'] if kind else []
            impact = sum(report['live_probes'].get(r, {}).get('connection', {}).get('event_rows', 0) for r in rules)
            record(check['check'], 'violation', rules, kind, impact, failure_code=check['failure_code'])
    paths = {p['id']: p for p in (graph or {}).get('attribution_paths', [])}
    definitions = {b['id']: b for b in (graph or {}).get('event_definitions', [])}
    for rule in es.get('event_rules', []):
        source = es.get('event_sources', {}).get(rule.get('source_id'), {})
        attribution = source.get('case_attribution', {})
        path = paths.get(rule.get('attribution_candidate_id') or attribution.get('attribution_candidate_id'))
        if (path and path.get('validation_status') == 'valid' and path.get('event_definition_id') ==
                rule.get('source_event_definition_id') and _path_signature(path.get('joins', [])) != _path_signature(attribution.get('relationship_path', []))):
            record('selected_path_drift', 'violation', [rule['id']], 'path', path_id=path['id'])
        definition = definitions.get(rule.get('source_event_definition_id'), {})
        selected = [t for t in definition.get('timestamp_candidates', []) if t.get('id') and
                    t['id'] == definition.get('ts_id')]
        if selected and timestamp_signature(selected[0]) != timestamp_signature(rule.get('timestamp', {})):
            record('selected_clock_drift', 'violation', [rule['id']], 'timestamp')
    execution = report['execution']
    if execution.get('passed'):
        rows, diagnostics = execution['event_log'], execution['diagnostics']
        labels = set(es.get('process_view', {}).get('target_activities', []))
        summary = build_process_summary(rows, query_id=es.get('id', ''), top_n=10, provenance_limit=0)
        metrics = report['extraction']['metrics']
        population = diagnostics.get('case_population')
        if population is not None:
            members = {r['case_id'] for r in population}
            outside = sum(r['case_id'] not in members for r in rows)
            if outside:
                record('population_escape', 'violation', impact=outside)
            empty = len(members - {r['case_id'] for r in rows})
            metrics.update(case_population_count=len(members), empty_case_count=empty,
                           empty_case_ratio=empty/len(members) if members else None)
            if empty:
                record('empty_cases', 'signal', impact=empty)
        metrics.update(singleton_denominator='cases_with_events', dfg_edges=summary['dfg_edges'],
                       timestamp_ties=summary['timestamp_order_anomalies'])
        observed = {r['activity'] for r in rows}
        missing = labels - observed
        if missing:
            record('zero_activity', 'signal', activities=sorted(missing))
        incident = set()
        by_case = defaultdict(list)
        for r in rows:
            by_case[r['case_id']].append(r)
        repeats = ties = 0
        for trace in by_case.values():
            if len(trace) > 1:
                incident.update(r['activity'] for r in trace)
            repeats += len(trace) - len({r['activity'] for r in trace})
            ties += len(trace) - len({r['timestamp'] for r in trace})
        for code, value in [('repeated_activity', repeats), ('timestamp_tie', ties),
                            ('singleton_cases', summary['singleton_case_count'])]:
            if value:
                record(code, 'signal', impact=value)
        if labels - incident:
            record('isolated_activity', 'signal', activities=sorted(labels - incident))
        for signal in report['extraction'].get('signals', []):
            record(signal['code'], 'violation' if signal['level']=='hard' else 'signal', **{'evidence': signal['evidence']})
        invalid = sum(r.get('activity') in (None, '') for r in rows)
        if invalid:
            record('missing_activity', 'violation', impact=invalid)
        identities = Counter(r.get('source_occurrence_id') for r in rows)
        if identities.get(None):
            record('missing_occurrence_id','violation',impact=identities[None])
        if es.get('es_version')==6 and any(n>1 for n in identities.values()):
            record('duplicate_occurrence','violation',impact=sum(n-1 for n in identities.values()))
    return sorted(findings, key=lambda f: (f['severity'] != 'violation', -f['impact'], f['kind'] != 'path', f['id']))








