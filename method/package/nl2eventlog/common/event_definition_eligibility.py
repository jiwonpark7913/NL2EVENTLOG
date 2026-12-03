"""Entity-scoped inventory reviews for constructed event definitions."""

from nl2eventlog.common.prompt_loader import load_prompt
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
from jsonschema import validate
from nl2eventlog.common.entity_identity import typed_entity_key
from nl2eventlog.common.event_clock import NON_OCCURRENCE_ROLES, scoped_event_clock
from nl2eventlog.common.llm_usage import chat_settings
from nl2eventlog.common.runtime_input_contract import EXECUTION_AXES, require_no_oracle_payload
from nl2eventlog.step1_understand.validate_event_attribution_paths import _json_key
from nl2eventlog.common.database_io import connect_readonly, quote_identifier
from nl2eventlog.step1_understand.review_entity_meanings import canonical_dictionary_citations
NEGATIVE = {'conflicting', 'rejected', 'invalid', 'failed'}
REVIEW = load_prompt('step1_understand', 'review_entity_event_inventory')
from nl2eventlog.common.json_schema import record
TEXT = {'type': 'string'}
CITATIONS = dict(type='array', items=record(id=TEXT, quote=TEXT))
PATH_DECISION = record(path_id=TEXT, status=dict(type='string', enum=['supported', 'incompatible', 'uncertain']),
                       role=dict(type='string', enum=['subject', 'related', 'unspecified']),
                       reason=TEXT, citations=CITATIONS)
INVENTORY_DECISION = record(id=TEXT, paths=dict(type='array', items=PATH_DECISION),
                            duplicate_of=TEXT, reason=TEXT, citations=CITATIONS)


def review_once(role, payload, client, model, cache=None):
    """PURPOSE: Execute one closed evidence review or reuse its exact reply.
    INPUT: Public cards and model client. OUTPUT: Decisions and usage/error receipt; no retry.
    """
    instruction = REVIEW
    schema = record(decisions=dict(type='array', items=INVENTORY_DECISION))
    require_no_oracle_payload(payload)
    statements = {}
    cards = []
    for definition in payload['definitions']:
        card = dict(definition)
        dictionary = card.pop('dictionary')
        statements.update((s['id'], s) for s in dictionary)
        card['dictionary_ids'] = [s['id'] for s in dictionary]
        cards.append(card)
    wire = json.dumps(dict(payload, definitions=cards, dictionary=statements),
                      sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    key = role + ':' + hashlib.sha256(json.dumps([model, instruction, schema, wire]).encode()).hexdigest()
    audit = dict(task=role, role=role, model=model, cache_key=key, cache_hit=cache is not None and key in cache,
                 errors=[], usage={}, entity_type_id=payload['entity_type']['id'], prompt={'system':instruction,'user':wire})
    try:
        if audit['cache_hit']:
            reply = cache[key]
        elif client is None:
            audit['errors'].append('llm_unavailable')
            return [], audit
        else:
            messages = [dict(role='system', content=instruction), dict(role='user', content=wire)]
            budget = getattr(client, 'pi_request_budget', None) if contextual else None
            if budget:
                from nl2eventlog.step2_retrieve_and_interpret.execute_model_roles import _input_tokens
                budget.reserve(_input_tokens(model, messages, schema))
            response = client.chat.completions.create(model=model, **chat_settings(model),
                messages=messages,
                response_format={'type':'json_schema','json_schema':dict(name=role, strict=True, schema=schema)})
            usage = getattr(response, 'usage', None)
            audit['usage'] = dict(input_tokens=getattr(usage,'prompt_tokens',0) or 0,
                                  output_tokens=getattr(usage,'completion_tokens',0) or 0)
            reply = json.loads(response.choices[0].message.content)
        validate(reply, schema)
        require_no_oracle_payload(reply)
        ids = [d['id'] for d in reply['decisions']]
        allowed = {d['id'] for d in payload['definitions']}
        if len(set(ids)) != len(ids) or not set(ids) <= allowed or (not contextual and set(ids) != allowed):
            raise ValueError('incomplete, duplicate or unknown review IDs')
        if not contextual:
            offered = {item['id']: {path['id'] for path in item['paths']} for item in cards}
            for item in reply['decisions']:
                ids = [path['path_id'] for path in item['paths']]
                if len(ids) != len(set(ids)) or set(ids) != offered[item['id']]:
                    raise ValueError('review must account for every supplied attribution path')
        if cache is not None:
            cache[key] = reply
        audit.update(audit['usage'])
        audit['output'] = reply
        return reply['decisions'], audit
    except Exception as error:
        audit['errors'].append(f'{type(error).__name__}: {error}')
        return [], audit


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
            pair = (typed_entity_key(mapping, json.loads(instance)), value)
            if source in by_source and by_source[source] != pair:
                return Counter()
            by_source[source] = pair
    return Counter(by_source.values())


def review_entity_events(graph, dd, database, client, model, cache=None):
    """PURPOSE: Grade all bindings, then review every ET's complete attributable inventory once.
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
    audits = []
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
                    timestamp=scoped_event_clock(event, times[event['ts_id']]), checks=event['extraction_checks'],
                    count=max(p['case_map']['validation']['source_rows'] for p in paths),
                    paths=[{'id': path['id'], 'joins': path['joins'],
                            'role': (path.get('role_validation') or {}).get('reference') or path.get('case_role'),
                            'subject_rule_ids': path.get('entity_subject_rule_ids', []),
                            'validation_status': path['validation_status']} for path in paths],
                    dictionary=attribution_dictionary(event, entity, paths, dd)))
            payload = dict(entity_type={'id':et,'name':entity.get('name')}, definitions=cards)
            decisions, audit = review_once('entity_event_review', payload, client, model, cache)
            graph.setdefault('entity_event_review_status', {})[et] = {
                'status':'incomplete' if audit['errors'] else 'reviewed', 'errors':list(audit['errors']),
                'candidate_count':len(cards), 'response_key':audit['cache_key']}
            audits.append(audit)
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
                    if evidence:
                        review[path_id] = dict(evidence, status=item['status'], role=item['role'])
                event['entity_reviews'][et] = {'attribution_paths': review}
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
