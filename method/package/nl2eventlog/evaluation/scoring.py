"""Score saved event logs using physical witnesses and reviewed Activity equivalence."""

from collections import Counter, defaultdict
from contextlib import closing
import json
from functools import lru_cache
from math import isfinite
import sqlite3
from pathlib import Path
from statistics import mean

from nl2eventlog.common.artifacts import digest, read, value_digest
from nl2eventlog.common.database_io import connect_readonly
from nl2eventlog.evaluation.activity_metrics import adjudicated, event_metrics, partition
from nl2eventlog.evaluation.airlineflow_references import AirlineFlowReferences
from nl2eventlog.evaluation.components import PI_FACETS, ComponentScorer, ratio
from nl2eventlog.evaluation.occurrences import TIMESTAMP_POLICY_VERSION, OccurrenceNormalizer
from nl2eventlog.evaluation.source_matching import metrics, source_key
from nl2eventlog.evaluation.witness import (
    direct_witnesses, output_id, projection_rows, reviewed_direct_witnesses, triple_id, witnessed_projection,
)

RUBRIC = Path(__file__).with_name('activity_rubric.json')
ABSTENTION = frozenset(('unsupported', 'rejected', 'selection_required', 'abstained',
                        'unresolved_grounding', 'insufficient_evidence', 'coverage_incomplete', 'unresolved'))
REVIEW_FIELDS = ('gold', 'predicted', 'source_table', 'clock', 'occurrence')
EVALUATOR_VERSION = 'nl2eventlog-physical-evaluator-v2'
OPERATIONS = ('input_tokens', 'output_tokens', 'construction_cost', 'request_cost', 'latency_seconds')


def review_registry(records):
    """PURPOSE: Validate final pairwise judgments against the official Activity rubric.
    INPUT: Reviewed candidate records with context, verdict, reason and justification.
    OUTPUT: Pair-to-verdict mapping. Missing and insufficient judgments remain unresolved.
    """
    reasons = read(RUBRIC)['decisions']
    decisions = {}
    for row in records:
        key = (*[row[field] for field in REVIEW_FIELDS],
               json.dumps(row.get('carrier_values', {}), sort_keys=True, ensure_ascii=False))
        if 'predicted_source_contexts' in row:
            contexts = {(context['source_table'], context['clock'], context['occurrence'],
                         json.dumps(context['carrier_values'], sort_keys=True, ensure_ascii=False))
                        for context in row['predicted_source_contexts']}
            key += (json.dumps(sorted(contexts), ensure_ascii=False),)
        verdict = row['verdict']
        if (row['reason'] not in reasons.get(verdict, {}) or not row['justification'].strip()
                or key in decisions or not all(isinstance(text, str) for text in key)):
            raise ValueError('Invalid or duplicate Activity equivalence judgment')
        decisions[key] = verdict
    return decisions


def source_evidence(evaluator, carrier_columns):
    """PURPOSE: Distinguish activity judgments in different carrier-value contexts.
    INPUT: Occurrence normalizer and independently specified carrier columns by source table.
    OUTPUT: Cached function returning canonical JSON carrier values for a verified source.
    """
    @lru_cache(maxsize=100_000)
    def describe(locator):
        """PURPOSE: Read carrier values through the verified typed key.
        INPUT: Physical source locator. OUTPUT: Canonical serialized mapping.
        """
        columns = tuple(sorted(carrier_columns.get(locator.table, ())))
        values = {}
        if columns:
            _, primary, known = evaluator.locators.tables[locator.table.casefold()]
            if len(columns) != len(set(columns)) or any(column.casefold() not in known for column in columns):
                raise ValueError('Unknown or duplicate reviewed carrier column')
            rows = evaluator.bound_rows(locator.table, primary, locator.record, columns)
            if len(rows) != 1:
                raise ValueError('Verified source key cannot resolve review context')
            values = dict(zip(columns, rows[0], strict=True))
        for column, value in values.items():
            if isinstance(value, bytes):
                values[column] = {'sqlite_type': 'blob', 'hex': value.hex()}
        return json.dumps(values, sort_keys=True, ensure_ascii=False)

    return describe


def source_key_encodings(outcome):
    """PURPOSE: Select the locator adapter from the frozen compiler specification.
    INPUT: Saved outcome. OUTPUT: Per-source encoding policy; absent metadata uses exact SQLite keys.
    """
    es = outcome.get('es') or {}
    compiled = outcome.get('source_format') == 'nl2eventlog_compiler_v1'
    if not compiled and 'pi_materialization_contract' not in es:
        return {}
    policies = defaultdict(set)
    for source in es.get('event_sources', {}).values():
        if source.get('encoding') in {'row', 'column'}:
            identity = source.get('event_identity') or {}
            policies[source['table']].add(identity.get('key_encoding') or 'legacy_cast_text')
    if any(len(choices) != 1 for choices in policies.values()):
        raise ValueError('Inconsistent compiler source key encodings')
    return {table: next(iter(choices)) for table, choices in policies.items()}


def score_log(outcome, evaluator, reference, gold_rows):
    """PURPOSE: Score one saved runtime outcome against independently witnessed Gold.
    INPUT: Prediction, SQL normalizer, reference contract and raw Gold occurrence rows.
    OUTPUT: Physical scores, confirmed and possible semantic scores, replay status and review candidates.
    """
    accepted = outcome['status'] == 'accepted'
    table = reference['case_table']
    gold = [evaluator.event(row, None, table, reference.get('sql'), reference=True)[0] for row in gold_rows]
    if any(source_key(event) is None or not event.activity for event in gold):
        raise ValueError('Every Gold occurrence requires a verified Case, activity, clock and source')
    answerable = reference.get('answerable', True)
    if (answerable and not gold and not reference.get('allow_empty', False)) or (not answerable and gold):
        raise ValueError('Gold cardinality is inconsistent with the registered answerability contract')
    result = {'status': outcome['status'], 'accepted': accepted, 'answerable': answerable,
              'evaluation_version': EVALUATOR_VERSION, 'timestamp_policy': TIMESTAMP_POLICY_VERSION}
    if not answerable:
        result['abstention'] = ('false_acceptance' if accepted else 'correct_abstention'
                                if outcome['status'] in ABSTENTION and str(outcome.get('reason', '')).strip()
                                else 'wrong_status')
        return result

    sql = outcome.get('sql')
    is_direct = outcome.get('source_format') == 'direct_triples'
    rows = outcome.get('rows', ()) if accepted else ()
    if is_direct:
        predicted = [(row, evaluator.direct_event(row, sql, table)) for row in rows]
    else:
        codecs = source_key_encodings(outcome)
        predicted = [(row, evaluator.event(row, outcome.get('case'), table, sql,
                      source_key_encoding=codecs.get(row.get('source_table')))[0]) for row in rows]
    replays = []
    expected, observed = defaultdict(Counter), defaultdict(Counter)
    for event in gold:
        expected[source_key(event)][event.activity] += 1

    verified = Counter()
    eligible_sources = None
    if is_direct and predicted:
        rebuilt, eligible_sources, replay_integrity = direct_witnesses(evaluator, sql, predicted, gold, table, replays)
        if (replay_integrity and reference.get('witness_reviews')
                and False not in evaluator.direct_case_evidence(sql, table)[0]):
            rebuilt.update(reviewed_direct_witnesses(evaluator, sql, predicted, table, reference['witness_reviews'],
                                                     rebuilt, eligible_sources, replays))
        for (coordinate, label, identity), count in rebuilt.items():
            observed[coordinate][label] += count
            verified[identity] += count
    else:
        witnesses = witnessed_projection(evaluator, sql, predicted, replays) if predicted else Counter()
        for row, event in predicted:
            identity = output_id(row)
            if (coordinate := source_key(event)) is not None and witnesses[identity]:
                witnesses[identity] -= 1
                verified[identity] += 1
                observed[coordinate][event.activity] += 1
        replay_integrity = bool(sql) and not any(r.get('projection_disagrees') or r['status'] == 'invalid_projection'
                                                 for r in replays)

    inferred = verified.copy()
    remainder = Counter()
    for row, event in predicted:
        identity = triple_id(row) if is_direct else output_id(row)
        if inferred[identity]:
            inferred[identity] -= 1
            continue
        if not event.activity or event.timestamp is None:
            continue
        if is_direct:
            case = event.case
            if case is None:
                # Value overlap can contribute only to the optimistic bound.
                case = evaluator.case(row.get('case_id'), {'table': table}, table)[0]
            if case is not None:
                remainder[(case, event.timestamp)] += 1
        elif event.source is not None and event.case is not None:
            remainder[source_key(event)] += 1

    replay_error = any(replay['status'] in {'timeout', 'sql_error'} for replay in replays)
    if not replay_integrity and not replay_error:
        remainder.clear()
    physical = sum(min(labels.total(), observed.get(key, Counter()).total()) for key, labels in expected.items())
    matching_groups, group_capacity, gold_remaining = {}, Counter(), Counter()
    for coordinate, labels in expected.items():
        case, source, timestamp = coordinate
        if is_direct and eligible_sources is not None and source not in eligible_sources:
            continue
        group = (case, timestamp) if is_direct else coordinate
        matching_groups[coordinate] = group
        count = labels.total()
        group_capacity[group] += count
        gold_remaining[group] += max(0, count - observed.get(coordinate, Counter()).total())
    possible = (remainder & gold_remaining).total()
    extraction = metrics(physical, len(predicted), len(gold))
    extraction_upper = metrics(physical + possible, len(predicted), len(gold))

    # A genuinely empty accepted projection still has to be reproducible.
    if accepted and not predicted:
        try:
            extraction['exact_match'] = extraction_upper['exact_match'] = (
                bool(sql) and not gold and not projection_rows(evaluator.connection, sql, replays,
                                                         triples=is_direct, strict_triples=is_direct))
        except (sqlite3.Error, ValueError, TypeError):
            extraction['exact_match'] = False
            extraction_upper['exact_match'] = not gold and replays[-1]['status'] in {'timeout', 'sql_error'}
    extraction['exact_match'] &= accepted
    extraction_upper['exact_match'] &= accepted
    result['extraction'] = extraction
    result['extraction_upper'] = extraction_upper
    result['extraction_exact'] = ('confirmed_exact' if extraction['exact_match'] else
                                  'unresolved' if extraction_upper['exact_match'] else 'confirmed_non_exact')
    result['possible_unverified_occurrences'] = possible
    result['replays'] = replays
    result['unwitnessed_prediction_events'] = len(predicted) - verified.total()

    decisions = review_registry(reference.get('activity_reviews', ()))
    describe = source_evidence(evaluator, reference.get('carrier_columns', {}))
    contexts = defaultdict(set)
    for (_, locator, _), labels in observed.items():
        discr = json.dumps(locator.occurrence, ensure_ascii=False) if locator.occurrence else ''
        context = (locator.table, locator.column, discr, describe(locator))
        for label in labels:
            contexts[label].add(context)
    contexts = {label: sorted(values) for label, values in contexts.items()}
    context_keys = {label: json.dumps(values, ensure_ascii=False) for label, values in contexts.items()}
    buckets, shapes, pairs = [], Counter(), set()
    for key in expected.keys() & observed.keys():
        _, locator, _ = key
        carrier = describe(locator)
        left, right = sorted(expected[key].items()), sorted(observed[key].items())
        edges = []
        for i, (gold_label, _) in enumerate(left):
            for j, (predicted_label, _) in enumerate(right):
                discr = json.dumps(locator.occurrence, ensure_ascii=False) if locator.occurrence else ''
                pair = (gold_label, predicted_label, locator.table, locator.column, discr, carrier,
                        context_keys[predicted_label])
                pairs.add(pair)
                edges.append((i, j, pair))
        buckets.append({'gold': [count for _, count in left], 'predicted': [count for _, count in right],
                        'edges': edges, 'coordinates': 1, 'unverified_group': matching_groups.get(key)})
        shapes[tuple(((label,), count) for label, count in left),
               tuple(((label,), count) for label, count in right)] += 1
    # Archived registries lack output-wide contexts. Prefer the exact newer judgment when both exist.
    decisions = {pair: decisions.get(pair, decisions.get(pair[:6], 'insufficient_evidence')) for pair in pairs}
    semantic = adjudicated({'extraction': extraction, 'physical_status': result['extraction_exact'],
                            'unverified_predicted_by_group': remainder, 'eligible_gold_by_group': group_capacity,
                            'gold_events': len(gold),
                            'predicted_events': len(predicted), 'source_buckets': buckets}, decisions)
    result['physical_replay_unresolved'] = result['extraction_exact'] == 'unresolved'
    result['event_log'] = semantic
    result['review_pairs'] = [
        dict(zip(REVIEW_FIELDS, pair[:5], strict=True), carrier_values=json.loads(pair[5]),
             predicted_source_contexts=[
                 {'source_table': table, 'clock': clock, 'occurrence': occurrence, 'carrier_values': json.loads(values)}
                 for table, clock, occurrence, values in contexts[pair[1]]],
             verdict=decisions[pair])
        for pair in sorted(pairs)
    ]
    result['activity_partition'] = partition(extraction['exact_match'],
                                            [(left, right, n) for (left, right), n in shapes.items()])
    return result


def acceptance_error_rate(wrong, unresolved, total):
    """PURPOSE: Use all registered runs for the wrong-acceptance denominator.
    INPUT: Confirmed and unresolved accepts and registered count. OUTPUT: Settled rate or bounds.
    """
    lower, upper = ratio(wrong, total), ratio(wrong + unresolved, total)
    return {**lower, 'value': None if unresolved else lower['value'], 'unresolved': unresolved,
            'registered_cohort_lower': lower['value'], 'registered_cohort_upper': upper['value']}


def summarize(results):
    """PURPOSE: Aggregate one registered cohort without silently dropping failed requests.
    INPUT: Query scores, independent component verdicts and optional measured operation values.
    OUTPUT: Exact rates, micro and macro metrics, coverage of judgments and operation totals.
    """
    answerable = [r for r in results if r['answerable']]
    metrics_out = {
        'completion_rate': ratio(sum(r['accepted'] for r in results), len(results)),
        'extraction_accuracy': ratio(sum(r['extraction']['exact_match'] for r in answerable), len(answerable)),
        'event_log_accuracy': ratio(sum(r['event_log']['joint'] == 'confirmed_exact' for r in answerable),
                                    len(answerable)),
        'event_log_unresolved': sum(r['event_log']['joint'] == 'unresolved' for r in answerable),
        'status_counts': dict(Counter(r['status'] for r in results)),
    }
    for metric, pending in (('extraction_accuracy', sum(r.get('physical_replay_unresolved', False) for r in answerable)),
                            ('event_log_accuracy', metrics_out['event_log_unresolved'])):
        confirmed = metrics_out[metric]['matched']
        metrics_out[metric + '_bounds'] = acceptance_error_rate(confirmed, pending, len(answerable))
    accepted = [r for r in results if r['accepted']]
    wrong = sum(not r['answerable'] or r['event_log']['joint'] == 'confirmed_non_exact' for r in accepted)
    pending = sum(r['answerable'] and r['event_log']['joint'] == 'unresolved' for r in accepted)
    metrics_out['wrong_acceptance_rate'] = acceptance_error_rate(wrong, pending, len(results))
    physical_pending = sum(r['answerable'] and r.get('physical_replay_unresolved', False) for r in accepted)
    physical_wrong = sum(not r['answerable'] or (not r.get('physical_replay_unresolved', False)
                         and not r['extraction']['exact_match']) for r in accepted)
    metrics_out['extraction_wrong_acceptance_rate'] = acceptance_error_rate(
        physical_wrong, physical_pending, len(results))
    if answerable:
        counts = [r['extraction'] for r in answerable]
        metrics_out['extraction_micro'] = event_metrics(*(sum(r[k] for r in counts)
            for k in ('true_positive', 'predicted_events', 'gold_events')))
        metrics_out['extraction_macro_f1'] = mean(r['f1'] for r in counts)
        counts = [r.get('extraction_upper', r['extraction']) for r in answerable]
        metrics_out['extraction_possible_micro'] = event_metrics(*(sum(r[k] for r in counts)
            for k in ('true_positive', 'predicted_events', 'gold_events')))
        metrics_out['extraction_possible_macro_f1'] = mean(r['f1'] for r in counts)
        for bound, key in (('lower', 'event_log'), ('upper', 'event_log_possible')):
            counts = [r['event_log'][bound] for r in answerable]
            metrics_out[key + '_micro'] = event_metrics(*(sum(r[k] for r in counts)
                for k in ('tp', 'predicted', 'gold')))
            metrics_out[key + '_macro_f1'] = mean(r['f1'] for r in counts)
    recoverability = [r['eeg_recoverability'] for r in results if r.get('eeg_recoverability') is not None]
    metrics_out['eeg_recoverability'] = ratio(sum(recoverability), len(recoverability))
    evaluable_pi = [r for r in results if r.get('pi_correctness_status') == 'unverified'
                    or r.get('pi_correctness') is not None]
    pi_yes = sum(r['pi_correctness'] is True for r in evaluable_pi)
    pi_pending = sum(r['pi_correctness'] is None for r in evaluable_pi)
    metrics_out['pi_correctness'] = acceptance_error_rate(pi_yes, pi_pending, len(evaluable_pi))
    metrics_out['pi_facet_rates'] = {}
    for facet in PI_FACETS:
        values = [r['pi_elements'][facet] for r in evaluable_pi if facet in (r.get('pi_elements') or {})]
        metrics_out['pi_facet_rates'][facet] = acceptance_error_rate(
            sum(value is True for value in values), sum(value is None for value in values), len(values))
    for key in OPERATIONS:
        values = [r['operations'][key] for r in results if r.get('operations', {}).get(key) is not None]
        if key == 'construction_cost':
            continue  # A reusable graph has a single construction receipt.
        metrics_out[key] = {'measured': len(values), 'total': sum(values) if values else None,
                            'mean': mean(values) if values else None}
    return metrics_out


def operational_values(receipt):
    """PURPOSE: Read token usage and latency from an actual run receipt.
    INPUT: Run artifact and optional independently metered costs.
    OUTPUT: Available nonnegative observations, leaving unknown measurements absent.
    """
    usage = receipt.get('usage')
    values = dict(receipt.get('operations') or {})
    if usage is not None:
        for key in ('input_tokens', 'output_tokens'):
            values[key] = sum(row.get(key, 0) for row in usage)
    if 'elapsed_seconds' in receipt:
        values['latency_seconds'] = receipt['elapsed_seconds']
    if any(key not in OPERATIONS or not isinstance(value, (int, float)) or not isfinite(value) or value < 0
           for key, value in values.items()):
        raise ValueError('Operational measurements must be finite nonnegative observations')
    return values


def evaluate(database, gold_manifest, predictions, *, graph=None, construction=None):
    """PURPOSE: Evaluate a registered cohort offline on one hash-bound SQLite snapshot.
    INPUT: Database and evaluator-only manifest, a qid-to-receipt mapping and optional saved EEG.
    OUTPUT: Per-request reports and aggregate metrics. Component judgments use authored references.
    """
    database, gold_manifest = Path(database).resolve(), Path(gold_manifest)
    spec = read(gold_manifest)
    database_hash = digest(database)
    if spec['database_sha256'] != database_hash:
        raise ValueError('Gold manifest and database bytes differ')
    queries = spec['queries']
    if not queries or len({row['qid'] for row in queries}) != len(queries):
        raise ValueError('Expected a nonempty cohort with unique query IDs')
    if set(predictions) - {row['qid'] for row in queries}:
        raise ValueError('Prediction manifest has unregistered query IDs')
    zone = spec['timezone']
    rows, graph_metrics = [], None
    graph_hash = value_digest(graph) if graph is not None else None
    with closing(connect_readonly(database)) as connection:
        component = None
        if graph is not None and (bundle := spec.get('airlineflow_components')):
            import sqlite3
            connection.row_factory = sqlite3.Row
            root = gold_manifest.parent
            freeze = read(root/bundle['freeze'])
            scale = bundle['scale']
            if freeze['variants'][scale]['database_sha256'] != database_hash:
                raise ValueError('Component reference and database bytes differ')
            component = ComponentScorer(connection, AirlineFlowReferences(connection, root/bundle['root'],
                                                                         freeze, scale), graph)
            graph_metrics = component.eeg()
        for ref in queries:
            receipt = predictions.get(ref['qid'], {'status': 'not_run'})
            recorded = receipt.get('release', {})
            if recorded.get('database_sha256', database_hash) != database_hash:
                raise ValueError('Prediction and database bytes differ for ' + ref['qid'])
            if graph is not None and recorded.get('eeg_sha256', graph_hash) != graph_hash:
                raise ValueError('Prediction and component EEG differ for ' + ref['qid'])
            clocks = {(clock['table'], clock['unit']): clock for clock in ref.get('clock_specs', ())}
            evaluator = OccurrenceNormalizer(connection, zone, clock_specs=clocks,
                alternate_keys=[(x['table'], x['columns']) for x in ref.get('alternate_keys', ())],
                derived_keys=ref.get('derived_keys', ()),
                reviewed_keys=[(x['table'], x['columns'], x['sql']) for x in ref.get('reviewed_keys', ())])
            outcome = receipt.get('outcome', receipt)
            if receipt.get('arm') in {'M0', 'M1'} and not outcome.get('source_format') and not any(
                    row.get('source_table') and row.get('source_record_id') is not None
                    for row in outcome.get('rows', ())):
                outcome = {**outcome, 'source_format': 'direct_triples'}
            gold_rows = ref['rows'] if 'rows' in ref else projection_rows(connection, ref['sql'])
            result = score_log(outcome, evaluator, ref, gold_rows)
            result.update(qid=ref['qid'], operations=operational_values(receipt))
            if component and ref.get('answerable', True):
                selected_pi = receipt.get('process_interpretation', outcome.get('pi'))
                pi = component.pi(ref['qid'], selected_pi)
                result['pi_correctness'] = pi['exact'] if result['status'] != 'not_run' else None
                result['pi_correctness_status'] = pi['status'] if result['status'] != 'not_run' else 'not_evaluable'
                result['eeg_recoverability'] = pi['recoverability']
                result['pi_elements'] = pi['elements'] if 'elements' in pi else None
            rows.append(result)
    if digest(database) != database_hash:
        raise ValueError('Database bytes changed during scoring')
    metrics_out = summarize(rows)
    if construction is None:
        builds = {value_digest(build): build for receipt in predictions.values()
                  if (build := receipt.get('release', {}).get('construction'))}
        construction = next(iter(builds.values())) if len(builds) == 1 else {}
    build = operational_values(construction)
    cost = construction.get('cost_usd')
    if cost is not None and (not isinstance(cost, (int, float)) or not isfinite(cost) or cost < 0):
        raise ValueError('Construction cost must be a nonnegative USD amount')
    metrics_out['construction_cost'] = cost
    metrics_out['construction_usage'] = build or None
    metrics_out['eeg_correctness'] = {k: v['correctness'] for k, v in graph_metrics.items()} if graph_metrics else None
    metrics_out['eeg_coverage'] = {k: v['coverage'] for k, v in graph_metrics.items()} if graph_metrics else None
    return {'evaluation_version': EVALUATOR_VERSION, 'timestamp_policy': TIMESTAMP_POLICY_VERSION,
            'rubric_sha256': digest(RUBRIC), 'database_sha256': database_hash,
            'metrics': metrics_out, 'eeg': graph_metrics, 'queries': rows}
