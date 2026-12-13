"""Entity-scoped inventory reviews for constructed event definitions."""

from nl2eventlog.common.prompt_loader import load_prompt
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
from jsonschema import validate
from nl2eventlog.common.sqlite_key_codec import decode_key_value
from nl2eventlog.common.entity_identity import typed_entity_key
from nl2eventlog.common.entity_event_review_wire import SCHEMA, compact_inventory, expand_decisions, focused_inventory
from nl2eventlog.common.event_clock import NON_OCCURRENCE_ROLES, scoped_event_clock
from nl2eventlog.common.llm_usage import chat_settings
from nl2eventlog.common.runtime_input_contract import EXECUTION_AXES, require_no_oracle_payload
from nl2eventlog.step1_understand.validate_event_attribution_paths import _json_key
from nl2eventlog.common.database_io import connect_readonly, quote_identifier
from nl2eventlog.step1_understand.review_entity_meanings import canonical_dictionary_citations
from nl2eventlog.step1_understand.semantic_decisions import decision_record, review_trigger
NEGATIVE = {'conflicting', 'rejected', 'invalid', 'failed'}
REVIEW = load_prompt('step1_understand', 'review_entity_event_inventory')

def review_once(role, payload, client, model, cache=None, *, focus=None):
    """PURPOSE: Request a closed inventory verdict or reuse an exact, revalidated response.
    INPUT: Public native ED inventory, model client and optional ED/path alias subset.
    OUTPUT: Native decisions and one usage/error audit. A length stop never supplies partial decisions.
    """
    require_no_oracle_payload(payload)
    packed, paths, dictionary = compact_inventory(payload)
    if focus is None:
        focus = dict(definitions=[row['id'] for row in packed['definitions']], paths=list(paths))
        if 'partitions' in packed:
            focus['partitions'] = [p['id'] for p in packed['partitions']]
    else:
        packed = focused_inventory(packed, focus)
    wire = json.dumps(packed, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    key = role + ':' + hashlib.sha256(json.dumps([model, REVIEW, SCHEMA, wire]).encode()).hexdigest()
    audit = dict(task=role, role=role, model=model, cache_key=key, cache_hit=cache is not None and key in cache,
                 errors=[], usage={}, entity_type_id=payload['entity_type']['id'], prompt={'system':REVIEW,'user':wire})
    try:
        if audit['cache_hit']:
            reply = cache[key]
        elif client is None:
            audit['errors'].append('llm_unavailable')
            return [], audit
        else:
            messages = [dict(role='system', content=REVIEW), dict(role='user', content=wire)]
            response = client.chat.completions.create(model=model, **chat_settings(model),
                messages=messages, response_format={'type':'json_schema',
                    'json_schema':dict(name=role, strict=True, schema=SCHEMA)})
            usage = getattr(response, 'usage', None)
            audit['usage'] = dict(input_tokens=getattr(usage,'prompt_tokens',0) or 0,
                                  output_tokens=getattr(usage,'completion_tokens',0) or 0)
            audit.update(audit['usage'])
            choice = response.choices[0]
            if getattr(choice, 'finish_reason', None) == 'length':
                audit['errors'].append('output_token_limit')
                audit['output_limited'] = True
                return [], audit
            reply = json.loads(choice.message.content)
        # Historical scripted path decisions carry a role but no relationship type.
        if isinstance(reply, dict) and isinstance(reply.get('paths'), list):
            reply = {**reply, 'paths': [{"relationship_kind": "unknown", **p} if isinstance(p, dict) else p
                                         for p in reply['paths']]}
        if isinstance(reply, dict):
            reply = {'partitions': [], **reply}
        validate(reply, SCHEMA)
        require_no_oracle_payload(reply)
        findings = {}
        decisions = expand_decisions(reply, payload['definitions'], paths, dictionary, focus,
                                     findings=findings, partitions=packed.get('partitions', []))
        audit['decision_findings'] = findings
        if cache is not None and not findings:
            cache[key] = reply
        audit['output'] = reply
        return decisions, audit
    except Exception as error:
        audit['errors'].append(f'{type(error).__name__}: {error}')
        return [], audit


def review_inventory(payload, client, model, cache, *, focus=None):
    """PURPOSE: Review pending ET decisions with one bounded split after a confirmed output limit.
    INPUT: Native ET inventory, client/cache, optional scopes. OUTPUT: Valid merged decisions and every audit.
    Both requests retain comparison context and carry only their own path decisions.
    """
    role = 'entity_event_review'
    decisions, audit = review_once(role, payload, client, model, cache, focus=focus)
    audits = [audit]
    if not audit.get('output_limited'):
        return decisions, audits
    work = []
    path_alias = 0
    for alias, card in enumerate(payload['definitions'], 1):
        if focus is None or alias in focus['definitions']:
            work.append(('definitions', alias))
        for _ in card['paths']:
            path_alias += 1
            if focus is None or path_alias in focus['paths']:
                work.append(('paths', path_alias))
    for alias, _ in enumerate(payload.get('pending_partitions', []), 1):
        if focus is None or alias in focus.get('partitions', []):
            work.append(('partitions', alias))
    middle = len(work) // 2
    if not middle:
        return [], audits
    merged = {}
    for subset in (work[:middle], work[middle:]):
        keys = ('definitions', 'paths', 'partitions') if payload.get('pending_partitions') else ('definitions', 'paths')
        batch_focus = {key: [alias for kind, alias in subset if kind == key] for key in keys}
        batch, receipt = review_once(role, payload, client, model, cache, focus=batch_focus)
        audits.append(receipt)
        for item in batch:
            target = merged.setdefault(item['id'], dict(id=item['id'], paths=[], duplicate_of='',
                                                        reason='', citations=[]))
            target['paths'].extend(item['paths'])
            if 'partition' in item:
                target['partition'] = item['partition']
            if item['duplicate_of']:
                target.update(duplicate_of=item['duplicate_of'], reason=item['reason'], citations=item['citations'])
    return list(merged.values()), audits


def classify_candidate(event, time):
    """PURPOSE: Grade an existing definition without changing any construction judgment.
    INPUT: Native binding and time unit. OUTPUT: Tier and single unconfirmed axis, if present.
    """
    checks = event['extraction_checks']
    missing = [axis for axis in EXECUTION_AXES if checks.get(axis) != 'supported']
    if not missing:
        return 1, None
    denied_clock = time.get('role_status') == 'supported' and time.get('semantic_role') in (NON_OCCURRENCE_ROLES | {'transaction_time', 'planned_time'})
    denied_occurrence = event.get('activity_semantics', {}).get('occurrence_reason') in {
        'snapshot_is_not_occurrence_evidence', 'column_interpretation_rejected_occurrence'}
    denied = (denied_occurrence or denied_clock or event.get('activity_label_issue') or event.get('conflicts') or
              any(event.get(field) in NEGATIVE for field in ('candidate_status','interpretation_status','validation_status')) or
              (event.get('timestamp_pairing') or {}).get('status') in NEGATIVE)
    if (not denied and len(missing) == 1 and checks[missing[0]] in {'unknown','unresolved','uncertain','ambiguous'}
            and event.get('table') and event.get('row_selection', {}).get('kind') in {'all_rows','equals'}
            and time.get('columns')):
        return 2, missing[0]
    return None, None


def decision_evidence(event, decision):
    """PURPOSE: Verify a semantic decision against the candidate's own physical rule and DD.
    INPUT: Existing candidate and one review decision. OUTPUT: Grounded evidence or None.
    """
    evidence = canonical_dictionary_citations(decision.get('citations'), event['review_dictionary'])
    if not evidence or not str(decision.get('reason') or '').strip():
        return None
    return {'reason':decision['reason'], 'citations':evidence}


def occurrence_counts(connection, event, unit, paths, maps):
    """PURPOSE: Count actual events by typed case and clock, preserving multiplicity across source rows.
    INPUT: Existing validated case maps and time binding. OUTPUT: Counter, empty on absent evidence.
    """
    by_source = {}
    from nl2eventlog.step1_understand.project_runtime_evidence_graph import _timestamp_candidate
    from nl2eventlog.step3_execute.compile_event_log_sql import _timestamp
    clock = _timestamp(_timestamp_candidate(unit), 's')
    for path in paths:
        mapping = maps.get(path['target_table_key_id'])
        if not mapping:
            return Counter()
        case = path['case_map']
        key = _json_key('s', event['source_row_key'])
        sql = ('SELECT m.source_event_id, m.case_id, ' + clock + ' FROM (' + case['map_sql'] +
               ') m JOIN ' + quote_identifier(event['table']) + ' s ON ' + key + '=m.source_event_id')
        for source, instance, value in connection.execute(sql, case.get('map_parameters', [])):
            if value is None:
                return Counter()
            pair = (typed_entity_key(mapping, map(decode_key_value, json.loads(instance))), value)
            if source in by_source and by_source[source] != pair:
                return Counter()
            by_source[source] = pair
    return Counter(by_source.values())


def review_entity_events(graph, dd, database, client, model, cache=None):
    """PURPOSE: Grade all bindings, then review every ET's complete attributable inventory.
    INPUT: Finalized native graph, public DD and source DB. OUTPUT: ET-local decisions and call audits.
    """
    times = {t['ts_id']:t for t in graph['timestamps']}
    events = {b['id']:b for b in graph['bindings']}
    for event in events.values():
        event['candidate_tier'], event['unresolved_axis'] = classify_candidate(
            event, scoped_event_clock(event, times[event['ts_id']]))
        event['entity_reviews'] = {}
        columns = {*times[event['ts_id']]['columns'], *event['source_row_key'], event['alpha'].get('column')}
        event['review_dictionary'] = [s for s in dd.get('semantic_statements', [])
                                      if not s.get('table') or s['table'] == event['table'] and
                                      (not s.get('column') or s['column'] in columns)]
    grouped = defaultdict(lambda: defaultdict(list))
    for path in graph.get('attribution_paths', []):
        if path['validation_status'] in {'valid','rule_confirmed_no_occurrences'}:
            grouped[path['to']][path['event_definition_id']].append(path)
        role = path.get('case_role') or (path.get('role_validation') or {}).get('reference') or {}
        status = 'supported' if role.get('dictionary_id') and role.get('quote') else 'unknown'
        path['semantic_relationship'] = decision_record(
            path['id'], 'attribution_role', role.get('role'), [role.get('dictionary_id')],
            {'entity_type': path['to'], 'event_definition': path['event_definition_id'],
             'path': path['id'], 'role_scope': path.get('role_scope'), 'applicability': path.get('applicability')},
            status=status, reason='documented_reference_role' if status == 'supported' else 'role_not_established')
    audits = []
    comparisons = defaultdict(set)
    pending = {bid for event in events.values() for bid in event.get('pending_partition_broad_ids', [])}
    partitions = {bid: set() for bid in pending}
    for relation in graph.get('event_definition_pair_relationships', []):
        pair = relation.get('binding_pair', [])
        if len(pair) != 2:
            continue
        left, right = pair
        if relation.get('relationship') == 'alternative' and relation.get('status') == 'supported':
            for broad, child in ((left, right), (right, left)):
                if (broad in pending and events[broad]['alpha']['kind'] == 'column'
                        and events[child]['alpha']['kind'] == 'value'
                        and events[broad]['ts_id'] == events[child]['ts_id']):
                    partitions[broad].add(child)
        if (relation.get('relationship') == 'alternative'
                or relation.get('status') in {'unknown', 'unresolved', 'ambiguous'}):
            comparisons[left].add(right)
            comparisons[right].add(left)
    for broad, children in partitions.items():
        for child in children:
            comparisons[broad].discard(child)
            comparisons[child].discard(broad)
    with closing(connect_readonly(database)) as connection:
        for entity in graph.get('concepts', []):
            et = entity['id']
            groups = grouped[et]
            cards = []
            for eid, paths in sorted(groups.items()):
                event = events[eid]
                if event['candidate_tier'] is None:
                    continue
                cards.append(dict(id=eid, tier=event['candidate_tier'], axis=event['unresolved_axis'],
                    activity=event['alpha'], source=event['table'], rows=event['row_selection'],
                    source_row_key=event['source_row_key'],
                    timestamp=scoped_event_clock(event, times[event['ts_id']]),
                    duplicate_dictionary=event['review_dictionary'],
                    paths=[{'id': path['id'], 'joins': path['joins'],
                            'role': (path.get('role_validation') or {}).get('reference') or path.get('case_role'),
                            'subject_rule_ids': path.get('entity_subject_rule_ids', []),
                            'validation_status': path['validation_status'],
                            'dictionary': attribution_dictionary(event, entity, [path], dd)} for path in paths],
                    dictionary=attribution_dictionary(event, entity, paths, dd)))
            if not cards:
                graph.setdefault('entity_event_review_status', {})[et] = {
                    'status':'no_candidates', 'errors':[], 'candidate_count':0, 'response_key':None}
                continue
            members = {card['id'] for card in cards}
            proposals = [dict(broad=broad, members=sorted(children)) for broad, children in sorted(partitions.items())
                         if len(children) >= 2 and {broad, *children} <= members]
            focus = {'definitions': [], 'paths': []}
            if proposals:
                focus['partitions'] = list(range(1, len(proposals) + 1))
            native_paths = {p['id']: p for paths in groups.values() for p in paths}
            path_alias = 0
            for alias, card in enumerate(cards, 1):
                if comparisons.get(card['id'], set()) & members:
                    focus['definitions'].append(alias)
                for path in card['paths']:
                    path_alias += 1
                    native_path = native_paths[path['id']]
                    if path['joins'] and review_trigger(native_path['semantic_relationship']):
                        focus['paths'].append(path_alias)
            if not any(focus.values()):
                graph.setdefault('entity_event_review_status', {})[et] = {
                    'status': 'grounded_context_only', 'errors': [], 'candidate_count': len(cards), 'response_key': None}
                continue
            payload = dict(entity_type={'id':et,'name':entity.get('name')}, definitions=cards)
            if proposals:
                payload['pending_partitions'] = proposals
            decisions, receipts = review_inventory(payload, client, model, cache, focus=focus)
            errors = [error for audit in receipts for error in audit['errors'] if error != 'output_token_limit']
            partial = any(audit.get('decision_findings') for audit in receipts) or not decisions
            graph.setdefault('entity_event_review_status', {})[et] = {
                'status':'incomplete' if errors or partial else 'reviewed', 'errors':errors,
                'candidate_count':len(cards), 'focus': focus, 'response_key':receipts[0]['cache_key']}
            audits.extend(receipts)
            duplicates = {}
            for decision in decisions:
                eid = decision['id']
                event = events[eid]
                paths = {path['id']: path for path in groups[eid]}
                review = {}
                for item in decision['paths']:
                    path_id = item['path_id']
                    dictionary = attribution_dictionary(event, entity, [paths[path_id]], dd)
                    evidence = decision_evidence({'review_dictionary': dictionary}, item)
                    if evidence or item['status'] == 'uncertain':
                        meaning = item.get('relationship_kind', 'unknown') if item['status'] == 'supported' else 'unknown'
                        judgment = dict(evidence or {}, status=item['status'], role=item['role'],
                                        relationship_kind=meaning)
                        review[path_id] = judgment
                        path = paths[path_id]
                        scope = {'entity_type': et, 'event_definition': eid, 'path': path_id,
                                 'role_scope': path.get('role_scope'), 'applicability': path.get('applicability')}
                        record = decision_record(path_id, 'attribution_role', item['role'],
                            [c['id'] for c in (evidence or {}).get('citations', [])], scope,
                            status={'supported':'supported', 'incompatible':'unsupported', 'uncertain':'unknown'}[item['status']],
                            reason=(evidence or {}).get('reason') or 'role_not_established')
                        record['relationship_kind'] = meaning
                        record['review_attempted'] = True
                        path['semantic_relationship'] = record
                event['entity_reviews'][et] = {'attribution_paths': review}
                if 'partition' in decision:
                    event.setdefault('partition_reviews', {})[et] = decision['partition']
                if decision['duplicate_of'] and decision_evidence(event, decision):
                    duplicates[eid] = decision['duplicate_of']
            maps = {m['representation_id']:m for m in entity.get('population', {}).get('maps', [])}
            signatures = {}
            members = {card['id'] for card in cards}
            for eid, representative in duplicates.items():
                visited = {eid}
                while representative in duplicates and representative not in visited:
                    visited.add(representative)
                    representative = duplicates[representative]
                if representative in visited or representative not in members:
                    continue
                retained = events[representative]
                source = events[eid]
                if source['candidate_tier'] == 1 and retained['candidate_tier'] != 1:
                    continue
                for identifier in (eid, representative):
                    if identifier not in signatures:
                        event = events[identifier]
                        unit = times[event['ts_id']]
                        signatures[identifier] = occurrence_counts(connection, event, unit, groups[identifier], maps)
                if signatures[eid] and signatures[eid] == signatures[representative]:
                    events[eid]['entity_reviews'][et].update(duplicate_of=representative,
                        verified_occurrences=sum(signatures[eid].values()))
    return audits


def attribution_dictionary(event, entity, paths, dictionary):
    """PURPOSE: Collect public statements relevant to the ED and the edges under review.
    INPUT: Native definition, ET, paths and normalized DD. OUTPUT: Deduplicated citation inventory.
    """
    endpoints = {(edge[side + '_table'], column) for path in paths for edge in path['joins']
                 for side in ('left', 'right') for column in edge[side + '_columns']}
    tables = {table for table, _ in endpoints} | {m['table'] for m in entity.get('population', {}).get('maps', [])}
    evidence = {item['id']: item for item in event['review_dictionary']}
    evidence.update((item['id'], item) for item in dictionary.get('semantic_statements', [])
                    if (item.get('table'), item.get('column')) in endpoints
                    or item.get('table') in tables and not item.get('column'))
    return list(evidence.values())
