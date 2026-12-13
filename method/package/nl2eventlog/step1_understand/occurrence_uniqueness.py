"""Deterministic source occurrence validation independent of semantic construction."""

from collections import Counter, defaultdict
from itertools import combinations
import json

from nl2eventlog.common.carrier_values import carrier_key
from nl2eventlog.common.sql_identifiers import quote_identifier
from nl2eventlog.common.schema_metadata import event_source_condition
from nl2eventlog.step1_understand.validate_event_attribution_paths import _json_key
from nl2eventlog.step3_execute.compile_event_log_sql import _condition


def occurrence_domains(definitions):
    """PURPOSE: Group executable scalar EDs without equating different clocks.
    INPUT: Projected definitions. OUTPUT: Domains keyed by table, typed key columns, unit and clock; unresolved IDs.
    """
    coordinates, unsupported = defaultdict(list), []
    for ed in definitions:
        if ed.get('extraction_status') != 'executable':
            continue
        units = ed.get('timestamp_candidates', ())
        identity = tuple(ed.get('source_row_key', ()))
        if (len(units) != 1 or units[0].get('kind') not in {'direct', 'epoch_seconds', 'epoch_ms'}
                or not units[0].get('column') or not identity):
            unsupported.append(ed['id'])
            continue
        clock = units[0]['column']
        discriminator = ed.get('independent_occurrence_identity')
        # A carrier label or ED ID is not proof of a distinct occurrence discriminator.
        proven = isinstance(discriminator, dict) and discriminator.get('verified') is True
        column = discriminator.get('column') if proven else None
        coordinates[ed['source_table'], identity, clock, column].append(ed)
    domains = {}
    for (table,identity,clock,discriminator), events in coordinates.items():
        unit = min(ed['ts_id'] for ed in events)
        domains[table,identity,unit,clock,discriminator] = events
    return domains, sorted(unsupported)


def include_scalar_clock_domains(graph, domains):
    """PURPOSE: Detect unassigned clock occurrences from independent source profiling.
    INPUT: Native/public source evidence and currently active scalar ED domains.
    OUTPUT: Domains including clocks with zero owners when a source key is verified.
    """
    native = graph.get('dbu_rewrite') or {}
    keys = {table['name']:tuple(table['primary_key']) for table in graph.get('tables', ())
            if table.get('primary_key')}
    proven = {(row['table'],tuple(row['columns'])) for row in native.get('key_profiles', ())
              if row.get('unique') and not row.get('null_count')}
    represented = {(domain[0], domain[3]) for domain in domains}
    result = dict(domains)
    for clock in native.get('timestamps', ()):
        fields = clock.get('columns', ())
        table, unit = clock.get('table'), clock.get('ts_id')
        key = keys.get(table)
        if (len(fields)==1 and not clock.get('json_path') and table and unit
                and (table,key) in proven and (table,fields[0]) not in represented):
            result[table,key,unit,fields[0],None] = []
            represented.add((table,fields[0]))
    return result


def equality_constraints(condition):
    """PURPOSE: Extract sufficient typed equality constraints for structural disjointness.
    INPUT: One trusted selector. OUTPUT: Per-column literal sets, or an empty local restriction.
    """
    kind = condition.get('kind')
    if kind == 'and':
        result = {}
        for term in condition['conditions']:
            for column, values in equality_constraints(term).items():
                result[column] = result.get(column, values) & values
        return result
    if kind == 'equals':
        return {condition['column']: {carrier_key(condition['value'])}}
    if kind == 'in':
        return {condition['column']: set(map(carrier_key, condition['values']))}
    return {}


def structural_pairs(definitions, binary_columns=()):
    """PURPOSE: Classify pair proofs without inferring business meaning from counts.
    INPUT: EDs and independently verified binary-comparison columns. OUTPUT: Pair status records.
    """
    constraints = [(ed, event_source_condition(ed)) for ed in definitions]
    result = []
    for (left, a), (right, b) in combinations(constraints, 2):
        x, y = equality_constraints(a), equality_constraints(b)
        distinct = any(not (x[col] & y[col]) and (
            col in binary_columns or all(kind != 'text' for kind, _ in x[col] | y[col]))
            for col in x.keys() & y.keys())
        result.append({'ed_ids': [left['id'], right['id']], 'status':
                       'Structurally Proven' if distinct else 'Identical Selector' if a == b else 'Unresolved'})
    return result


def source_projection(domain, definitions, *, eligible=None, within=None, attributes=()):
    """PURPOSE: Compile one deterministic row scan with real ED membership predicates.
    INPUT: Domain, trusted EDs and optional independent validity or sample filter SQL.
    OUTPUT: SELECT with typed source ID, eligible flag, owner flags and optional sample attributes.
    """
    table, key, _unit, clock, discriminator = domain
    identity = (*key, discriminator) if discriminator and discriminator not in key else key
    q = lambda name: f's0.{quote_identifier(name)}'
    clock_valid = f'{q(clock)} IS NOT NULL'
    if eligible is None:
        eligible = 'NULL'
    flag_sql = [_condition({'source_condition': event_source_condition(ed)}) for ed in definitions]
    owners = ', '.join(
        f'CASE WHEN {clock_valid} AND ({flag}) THEN {index} END' for index, flag in enumerate(flag_sql)
    )
    required_keys = ' AND '.join(f'{q(name)} IS NOT NULL' for name in identity)
    attrs = ''.join(f', {q(field)} AS {quote_identifier(field)}' for field in attributes)
    return (f'SELECT {_json_key("s0", identity)} AS source_id, ({eligible}) AS eligible, '
            f'{clock_valid} AS timed, json_array({owners}) AS owners{attrs} FROM '
            f'{quote_identifier(table)} s0 WHERE {required_keys}' + (f' AND ({within})' if within else ''))


def summarize_sources(connection, domain, definitions, *, eligible=None, within=None):
    """PURPOSE: Count ownership and same-label duplicates inside SQLite.
    INPUT: Read-only DB, one source domain, definitions, validity SQL and optional row selection.
    OUTPUT: Parsed coverage metrics, hit counts, pair witnesses and report scope.
    """
    statement = source_projection(domain, definitions, eligible=eligible, within=within)
    patterns = connection.execute(
        f'SELECT eligible,timed,owners,count(*),min(source_id) FROM ({statement}) GROUP BY eligible,timed,owners')
    counts, pairs, mask_counts = Counter(), Counter(), Counter()
    examples = {}
    for valid, timed, owners, n, witness in patterns:
        indices = [i for i in json.loads(owners) if i is not None]
        counts['scanned_rows'] += n
        if not timed:
            counts['untimed'] += n
        if valid is None and timed:
            counts['unresolved'] += n
            counts['unresolved_with_owner' if indices else 'unresolved_without_owner'] += n
        elif valid == 1:
            counts['valid'] += n
            counts['missing' if not indices else 'unique' if len(indices) == 1 else 'conflict'] += n
        elif timed and indices:
            counts['outside_validity'] += n
        if indices:
            mask_counts[tuple(indices)] += n
        if len(indices) > 1:
            counts['observed_overlap'] += n
            activities = {definitions[i].get('canonical_activity_id') or definitions[i]['id'] for i in indices}
            labels = {definitions[i].get('activity_label') for i in indices}
            if len(activities) > 1:
                counts['different_activity_overlap'] += n
            if len(labels) < len(indices):
                counts['same_label_overlap'] += n
            for a, b in combinations(indices, 2):
                pair = definitions[a]['id'], definitions[b]['id']
                pairs[pair] += n
                examples.setdefault(pair, witness)
    status = ('Confirmed Conflict' if counts['observed_overlap'] else
              'Sampled — No Conflict Observed' if within is not None else
              'Exhaustively Verified' if eligible is not None and not counts['missing'] else 'Unresolved')
    return {'status': status, 'counts': dict(counts), 'masks': dict(mask_counts),
            'pairs': [{'ed_ids': pair, 'count': n, 'source_key': examples[pair]} for pair, n in sorted(pairs.items())]}


def documented_clock_scope(domain, graph):
    """PURPOSE: Recognize a conservative independent DD universe for scalar observed events.
    INPUT: Source domain and runtime graph with public dictionary and independent clock provenance.
    OUTPUT: Validity SQL and an evidence receipt; unresolved language remains unclassified.
    """
    table, _key, unit, clock, _disc = domain
    dictionary = graph.get('data_dictionary') or {}
    doc = next((item for item in dictionary.get('columns', ())
                if item.get('table') == table and item.get('column') == clock), {})
    raw = ((graph.get('dbu_rewrite') or {}).get('timestamps') or graph.get('timestamp_units') or ())
    stored = next((item for item in raw if (item.get('ts_id') or item.get('id')) == unit), {})
    text = doc.get('definition', '')
    role = stored.get('semantic_role')
    if role in {'scheduled_time', 'estimated_time', 'ingestion_time', 'recorded_time', 'non_event_time'}:
        return '0', {'basis': 'documented_non_occurrence_clock', 'evidence': doc.get('id'), 'role': role}
    if (role in {'business_occurrence', 'effective_time'} and stored.get('role_status') == 'supported'
            and text and stored.get('confidence_basis') == 'explicit_dictionary'
            and not stored.get('row_value_scope') and not doc.get('state_history')):
        from nl2eventlog.common.event_clock import documented_represented_clock
        if not documented_represented_clock(text):
            return f's0.{quote_identifier(clock)} IS NOT NULL', {
                'basis': 'independent_dictionary_actual_clock', 'evidence': doc.get('id'), 'role': role}
    return None, {'basis': 'independent_validity_unresolved', 'evidence': doc.get('id'), 'role': role}
