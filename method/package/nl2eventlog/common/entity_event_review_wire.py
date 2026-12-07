"""Compact ET inventory transport, with native IDs and citation text kept locally."""
from collections import Counter


import json

from nl2eventlog.common.json_schema import record
from nl2eventlog.step1_understand.review_entity_meanings import canonical_dictionary_citations

ID = {'type': 'integer'}
IDS = {'type': 'array', 'items': ID}
TEXT = {'type': 'string'}
SCHEMA = record(
    reviewed=IDS,
    paths={'type': 'array', 'items': record(
        id=ID, status={'type': 'string', 'enum': ['supported', 'incompatible', 'uncertain']},
        role={'type': 'string', 'enum': ['subject', 'related', 'unspecified']},
        relationship_kind={'type': 'string', 'enum': ['reference', 'part_of', 'unknown']}, reason=TEXT, evidence=IDS)},
    duplicates={'type': 'array', 'items': record(id=ID, of=ID, reason=TEXT, evidence=IDS)},
    partitions={'type': 'array', 'items': record(
        id=ID, status={'type': 'string', 'enum': ['supported', 'incompatible', 'uncertain']},
        reason=TEXT, evidence=IDS)},
)
CLOCK_FIELDS = (
    'columns', 'source', 'json_path', 'detected_format', 'precision', 'timezone', 'semantic_role',
    'role_status', 'time_role', 'occurrence_phase', 'documented_event_activity',
)


def compact_inventory(payload):
    """PURPOSE: Share dictionary statements and join edges across one ET's fixed inventory.
    INPUT: Native ED cards with scoped clocks, path cards and public statement inventories.
    OUTPUT: JSON-ready cards and local lookup maps for definitions, paths and evidence.
    """
    definitions, paths, edges, dictionary = [], {}, {}, {}
    evidence = {}
    for card in payload['definitions']:
        statements = card['dictionary']
        for row in statements:
            dictionary[evidence.setdefault(row['id'], len(evidence) + 1)] = row
        base = card.get('duplicate_dictionary', statements)
        base_ids = {row['id'] for row in base}
        clock = card.get('timestamp', {})
        timestamp = {key: clock[key] for key in CLOCK_FIELDS if clock.get(key) is not None}
        # Role evidence can refer to a selector or clock description outside the ED's citation scope.
        known_text = {row['text'] for row in statements}
        notes = list(dict.fromkeys(item.get('detail') or item.get('quote')
                                   for item in clock.get('role_evidence', [])))
        notes = [note for note in notes if note and note not in known_text]
        if notes:
            timestamp['role_notes'] = notes
        alias = len(definitions) + 1
        definition = {key: card[key] for key in ('activity', 'source', 'rows', 'source_row_key', 'axis')
                      if card.get(key) is not None}
        definition.update(id=alias, clock=timestamp, evidence=[evidence[row['id']] for row in base], paths=[])
        for path in card['paths']:
            path_id = len(paths) + 1
            paths[path_id] = (alias, path)
            joins = [edges.setdefault(json.dumps(edge, ensure_ascii=False, sort_keys=True,
                                                separators=(',', ':')), len(edges) + 1)
                     for edge in path.get('joins', [])]
            item = dict(id=path_id, joins=joins)
            extra = [evidence[row['id']] for row in path.get('dictionary', statements) if row['id'] not in base_ids]
            if extra:
                item['evidence'] = extra
            for key in ('role', 'subject_rule_ids', 'validation_status'):
                if path.get(key):
                    item[key] = path[key]
            definition['paths'].append(item)
        definitions.append(definition)
    wire = dict(entity_type=payload['entity_type'], definitions=definitions,
                joins={alias: json.loads(edge) for edge, alias in edges.items()},
                dictionary={alias: {key: value for key, value in row.items() if key != 'id'}
                            for alias, row in dictionary.items()})
    if proposals := payload.get('pending_partitions'):
        aliases = {card['id']: i for i, card in enumerate(payload['definitions'], 1)}
        wire['partitions'] = [dict(id=i, broad=aliases[row['broad']],
                                   members=[aliases[eid] for eid in row['members']])
                              for i, row in enumerate(proposals, 1)]
    return wire, paths, dictionary


def focused_inventory(wire, focus):
    """PURPOSE: Keep every ED available for duplicate comparisons while limiting path review work.
    INPUT: Complete packed ET request and its requested ED/path aliases.
    OUTPUT: Same aliases and definition evidence, just the requested paths and their dependencies.
    Native lookup maps remain unchanged for reply validation and physical replay.
    """
    requested = set(focus['paths'])
    definitions = [dict(row, paths=[path for path in row['paths'] if path['id'] in requested])
                   for row in wire['definitions']]
    paths = [path for definition in definitions for path in definition['paths']]
    joins = {identifier for path in paths for identifier in path['joins']}
    evidence = {identifier for row in [*definitions, *paths] for identifier in row.get('evidence', [])}
    if 'partitions' in wire:
        requested_partitions = set(focus.get('partitions', []))
        wire = {**wire, 'partitions': [p for p in wire['partitions'] if p['id'] in requested_partitions]}
    return {**wire, 'focus': focus, 'definitions': definitions,
            'joins': {key: value for key, value in wire['joins'].items() if int(key) in joins},
            'dictionary': {key: value for key, value in wire['dictionary'].items() if int(key) in evidence}}


def expand_decisions(reply, definitions, paths, dictionary, focus, *, findings=None, partitions=()):
    """PURPOSE: Verify individual scope/evidence and preserve good decisions from a partial response.
    INPUT: Schema-validated reply, native records, requested aliases and optional findings dictionary.
    OUTPUT: Valid decisions with native IDs; missing, duplicate or unoffered work is recorded independently.
    """
    if findings is None:
        findings = {}
    reviewed = reply['reviewed']
    returned_paths = [row['id'] for row in reply['paths']]
    selected = {
        'definitions': (reviewed, set(focus['definitions'])),
        'paths': (returned_paths, set(focus['paths'])),
        'partitions': ([row['id'] for row in reply['partitions']], set(focus.get('partitions', []))),
    }
    valid = {}
    for kind, (answers, requested) in selected.items():
        duplicates = {key for key, count in Counter(answers).items() if count > 1}
        valid[kind] = (set(answers) & requested) - duplicates
        for reason, ids in (("missing", requested - valid[kind]), ("unoffered", set(answers) - requested),
                            ("duplicate", duplicates)):
            if ids:
                findings[kind + "_" + reason] = sorted(ids)
    reviewed = valid['definitions']
    returned_paths = valid['paths']
    decisions = {alias: dict(id=card['id'], paths=[], duplicate_of='', reason='', citations=[])
                 for alias, card in enumerate(definitions, 1)}
    duplicate_ids = set()
    for row in reply['duplicates']:
        alias, target = row['id'], row['of']
        if alias not in reviewed or alias in duplicate_ids or target not in decisions or alias == target:
            findings.setdefault('invalid_duplicate_nomination', []).append(alias)
            if alias in decisions:
                decisions[alias].update(duplicate_of='', reason='', citations=[])
            continue
        duplicate_ids.add(alias)
        card = definitions[alias - 1]
        try:
            citations = expand_citations(row, dictionary, card.get('duplicate_dictionary', card['dictionary']))
        except ValueError:
            findings.setdefault('invalid_duplicate_evidence', []).append(alias)
            continue
        decisions[alias].update(duplicate_of=decisions[target]['id'], reason=row['reason'], citations=citations)
    for row in reply['paths']:
        if row['id'] not in returned_paths:
            continue
        alias, path = paths[row['id']]
        card = definitions[alias - 1]
        try:
            citations = expand_citations(row, dictionary, path.get('dictionary', card['dictionary']),
                                         required=row['status'] != 'uncertain')
        except ValueError:
            findings.setdefault('invalid_path_evidence', []).append(row['id'])
            continue
        decisions[alias]['paths'].append(dict(path_id=path['id'], status=row['status'], role=row['role'],
                                             relationship_kind=row.get('relationship_kind', 'unknown'),
                                             reason=row['reason'], citations=citations))
    included = set(reviewed) | {paths[alias][0] for alias in returned_paths}
    offered = {p['id']: p for p in partitions}
    for row in reply['partitions']:
        if row['id'] not in valid['partitions']:
            continue
        proposal = offered[row['id']]
        involved = [definitions[i - 1] for i in [proposal['broad'], *proposal['members']]]
        allowed = {item['id']: item for card in involved
                   for item in card.get('duplicate_dictionary', card['dictionary'])}
        try:
            citations = expand_citations(row, dictionary, list(allowed.values()),
                                         required=row['status'] != 'uncertain')
        except ValueError:
            findings.setdefault('invalid_partition_evidence', []).append(row['id'])
            continue
        decisions[proposal['broad']]['partition'] = dict(members=[card['id'] for card in involved[1:]],
            status=row['status'], reason=row['reason'], citations=citations)
        included.add(proposal['broad'])
    return [value for alias, value in decisions.items() if alias in included]


def expand_citations(decision, dictionary, allowed, *, required=True):
    """PURPOSE: Resolve offered aliases against the scope of the individual judgment.
    INPUT: Decision, alias lookup, and path-local or ED-only public statements.
    OUTPUT: Full native dictionary citations, or empty for an ungrounded uncertain path.
    """
    references = decision['evidence']
    if not references and not required:
        return []
    if len(set(references)) != len(references) or any(alias not in dictionary for alias in references):
        raise ValueError('duplicate or unknown evidence IDs')
    citations = canonical_dictionary_citations([dictionary[alias]['id'] for alias in references],
                                               allowed, references=True)
    if not citations or not decision['reason'].strip():
        raise ValueError('judgment requires a reason and in-scope evidence')
    return citations
