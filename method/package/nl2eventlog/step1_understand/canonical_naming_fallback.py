"""Construct a display name from established occurrence evidence without changing ownership."""

from nl2eventlog.step1_understand.canonical_naming_evidence import GENERIC, name_key
from nl2eventlog.step1_understand.resolve_activity_meanings import activity_label_issue

LLM_VALIDATED = 'llm_validated'
EXISTING_NAME_PRESERVED = 'existing_name_preserved'
DETERMINISTIC_FALLBACK = 'deterministic_fallback'
RESOLVED = 'resolved'
SEMANTIC_UNRESOLVED = 'semantic_unresolved'

# These are controlled lifecycle markers, independent of the source domain.
STAGES = {
    'issuance': 'issue', 'issued': 'issue', 'submission': 'submit', 'submitted': 'submit',
    'posting': 'post', 'posted': 'post', 'start': 'start', 'started': 'start', 'began': 'start',
    'completion': 'complete', 'completed': 'complete', 'finished': 'complete',
    'captured': 'capture', 'authorized': 'authorize', 'received': 'receive', 'dispatched': 'dispatch',
}
STAGE_LABELS = {
    'issue': 'issued', 'submit': 'submitted', 'post': 'posted', 'start': 'started',
    'complete': 'completed', 'capture': 'captured', 'authorize': 'authorized',
    'receive': 'received', 'dispatch': 'dispatched',
}
UNDERSPECIFIED = {'event', 'activity', 'occurrence', 'event occurrence'}


def activity_stage(label):
    """PURPOSE: Recognize explicit lifecycle markers. INPUT: Display text. OUTPUT: Controlled stage or None."""
    words = name_key(label).split()
    return STAGES.get(words[-1]) if words else None


def _usable(label, identifiers=(), *, existing_verified=False):
    """PURPOSE: Check a display label. INPUT: Proposed name, raw codes and prior semantic support. OUTPUT: Usable label flag."""
    return (isinstance(label, str) and bool(label.strip())
            and name_key(label) not in UNDERSPECIFIED
            and (existing_verified or name_key(label) not in GENERIC)
            and activity_label_issue(label, identifier_values=identifiers) is None)


def _phase(binding):
    """PURPOSE: Read a validated lifecycle stage. INPUT: Owner's native evidence. OUTPUT: Controlled phase or None."""
    pairing = binding.get('timestamp_pairing') or {}
    phase = pairing.get('phase') if pairing.get('status') in {'supported', 'supported_by_review'} else None
    signature = binding.get('semantic_signature') or {}
    if not phase and signature.get('interpretation_status') == 'supported':
        phase = signature.get('temporal_role')
    normalized = STAGES.get(phase, phase) if isinstance(phase, str) else None
    return normalized if normalized in STAGE_LABELS else None


def _scope_label(binding):
    """PURPOSE: Construct a last-resort display identifier. INPUT: Verified source, clock and typed selector.
    OUTPUT: A stable name and definition with no inferred business action.
    """
    source = binding.get('table') or binding.get('source_table') or binding['id']
    clock = binding.get('occurrence_time_source') or {}
    columns = clock.get('columns') or binding.get('timestamp_columns') or ()
    parts = [str(source).strip() or binding['id']]
    if columns:
        parts.append(' + '.join(map(str, columns)))
    elif binding.get('ts_id'):
        parts.append(binding['ts_id'])
    if clock.get('json_path'):
        parts.append(str(clock['json_path']))
    alpha = binding.get('alpha') or {}
    if alpha.get('kind') == 'value' and alpha.get('column') and alpha.get('value') is not None:
        parts.append(f"{alpha['column']} = {alpha['value']!r}")
    if binding.get('documented_source_conditions'):
        parts.append(binding['id'])
    return ' · '.join(parts), f"Verified source occurrence for {', '.join(parts)}."


def _grounded_history(binding, history, rejected, phase, identifiers):
    """PURPOSE: Retain distinct, compatible facts from independently verified equivalent candidates.
    INPUT: Owner, historical cards, negative judgments, known phase and raw codes. OUTPUT: Stable scoped facts.
    """
    equivalents = set(binding.get('canonical_equivalent_source_ids') or ())
    facts = {}
    for ref, candidate in sorted(history.items(), key=lambda item: (item[1].get('candidate_id') or '', item[0])):
        source_id = candidate.get('candidate_id')
        name = candidate.get('name')
        signature = candidate.get('semantic_signature') or {}
        definition = candidate.get('description') or candidate.get('candidate_event_meaning')
        old_phase = activity_stage(name) or signature.get('temporal_role')
        old_phase = STAGES.get(old_phase, old_phase)
        if (source_id not in equivalents or ref in rejected
                or name_key(name) in rejected or name_key(definition) in rejected
                or candidate.get('interpretation_status') != 'supported'
                or candidate.get('occurrence_status') != 'supported'
                or (phase in STAGE_LABELS and old_phase in STAGE_LABELS and phase != old_phase)):
            continue
        citations = list(dict.fromkeys([
            *(x.get('evidence_id') for x in (candidate.get('citations') or ()) if isinstance(x, dict)),
            *(signature.get('evidence_refs') or ()),
        ]))
        citations = [ref for ref in citations if ref]
        usable_name = name.strip() if _usable(name, identifiers) else None
        description = definition.strip() if isinstance(definition, str) else ''
        if not description or name_key(description) == name_key(usable_name):
            description = None
        key = (name_key(usable_name), name_key(description))
        if not citations or not any(key):
            continue
        fact = facts.setdefault(key, {'candidate_id':source_id,'name':usable_name,'definition':description,
                                      'evidence_ids':[]})
        fact['evidence_ids'] = list(dict.fromkeys([*fact['evidence_ids'], *citations]))
    return list(facts.values())


def _semantic_presentation(binding, history, decision, source_name, source_definition):
    """PURPOSE: Prefer a verified name or infer presentation from compatible scoped evidence.
    INPUT: Verified binding, historical fact cards, validated judgments and source presentation. OUTPUT: Name, definition and lineage.
    """
    semantics = binding.get('activity_semantics') or {}
    signature = binding.get('semantic_signature') or {}
    rejected = {item['candidate_ref'] for item in (decision or {}).get('candidate_judgments', ())
                if item['disposition'] in {'incorrect', 'other_stage'}}
    for ref in tuple(rejected):
        if candidate := history.get(ref):
            rejected.update(filter(None, (name_key(candidate.get(field))
                                          for field in ('name', 'description', 'candidate_event_meaning'))))
    phase = _phase(binding)
    alpha = binding.get('alpha') or {}
    identifiers = [alpha['value']] if alpha.get('kind') == 'value' and alpha.get('value') is not None else []
    facts = _grounded_history(binding, history, rejected, phase, identifiers)
    existing_verified = (signature.get('naming_status')=='resolved' or
                         (semantics.get('status')=='supported' and semantics.get('occurrence_status')=='supported'))
    current = next((x for x in (binding.get('activity_label'), binding.get('activity'), alpha.get('name'))
                    if _usable(x, identifiers, existing_verified=existing_verified) and name_key(x) not in rejected
                    and (not phase or activity_stage(x) in {None, phase})), None)
    name = current.strip() if current else None
    method = EXISTING_NAME_PRESERVED if name else DETERMINISTIC_FALLBACK
    if not name:
        names = {name_key(fact['name']): fact['name'] for fact in facts if fact['name']}
        if len(names) == 1:
            name, = names.values()
        code_meaning = semantics.get('code_meaning')
        if (not name and not names and phase and alpha.get('kind') == 'value'
                and semantics.get('status') == 'supported'
                and semantics.get('occurrence_status') == 'supported' and semantics.get('citations')
                and name_key(code_meaning) not in rejected
                and _usable(code_meaning, identifiers) and activity_stage(code_meaning) in {None, phase}):
            name = code_meaning.strip()
        if name and not activity_stage(name) and phase in STAGE_LABELS:
            name = f'{name} {STAGE_LABELS[phase]}'

    status = RESOLVED if name and not decision else SEMANTIC_UNRESOLVED
    excluded = {name_key(name), name_key(current), name_key(binding.get('activity_label')),
                name_key(alpha.get('name'))} | rejected
    description = next((text.strip() for text in (signature.get('description'), semantics.get('event_label'))
                        if isinstance(text, str) and len(name_key(text).split()) >= 3
                        and name_key(text) not in excluded), None)
    if not description:
        description = next((fact['definition'] for fact in facts if fact['definition']), None)
    return {'name': name or source_name, 'business_definition': description or source_definition,
            'method': method, 'semantic_status': status, 'historical_evidence': facts}


def fallback_name(binding, history, decision=None):
    """PURPOSE: Always present a verified occurrence even when optional semantic evidence fails.
    INPUT: Executable binding, historical evidence and optional validated judgments. OUTPUT: Display and certainty with an error if needed.
    """
    source_name, source_definition = _scope_label(binding)
    try:
        return _semantic_presentation(binding, history, decision, source_name, source_definition)
    except Exception as exc:
        return {'name':source_name,'business_definition':source_definition,'method':DETERMINISTIC_FALLBACK,
                'semantic_status':SEMANTIC_UNRESOLVED,'historical_evidence':[],
                'fallback_error':type(exc).__name__}
