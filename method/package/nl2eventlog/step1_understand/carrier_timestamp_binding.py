"""Evidence-based relationships between individual carrier values and source clocks."""

import re

from nl2eventlog.common.event_clock import documented_message_receipt_clock

from nl2eventlog.step1_understand.detect_and_normalize_timestamps import (
    clock_assertion, documented_action_clock, name_tokens, occurrence_time_policy,
)

_PHASE_TERMS = {
    'issue': {'issuance', 'issued'},
    'start': {'start', 'started', 'beginning', 'began', 'commenced'},
    'complete': {'finish', 'finished', 'end', 'ended', 'complete', 'completed', 'completion'},
}
_CLOCK_WORDS = {'actual', 'utc', 'date', 'time', 'timestamp', 'of', 'for', 'the', 'this', 'a', 'an'}
_ENDPOINT_CONNECTORS = {'at', 'which', 'was', 'is', 'were', 'assigned', 'confirmed', 'recorded'}
_WORK_TERMS = {'job', 'jobs', 'task', 'tasks', 'operation', 'operations', 'work'}


def documented_phase(unit, definition):
    """PURPOSE: Identify an explicit actual-occurrence endpoint. INPUT: Timestamp unit and DD prose. OUTPUT: Phase or None."""
    if (unit.get('json_path') or len(unit['columns']) != 1 or unit.get('semantic_role') != 'business_occurrence'
            or not occurrence_time_policy(unit)['eligible']):
        return None
    words = set(name_tokens(definition.split(';', 1)[0]))
    if words & {'unsuccessful', 'unsuccessfully', 'failed', 'failure', 'reported', 'recorded'}:
        return None
    matches = [phase for phase, terms in _PHASE_TERMS.items() if words & terms]
    return matches[0] if len(matches) == 1 else None


def _endpoint_subject(definition, phase):
    """PURPOSE: Extract the subject shared by start and completion clock descriptions.
    INPUT: Public clock prose and its established phase. OUTPUT: Normalized subject tokens.
    """
    return tuple(word for word in name_tokens(definition.split(';', 1)[0])
                 if word not in _PHASE_TERMS[phase] | _CLOCK_WORDS)


def _work_subject(subject):
    """PURPOSE: Compare equivalent generic work-record nouns.
    INPUT: Documented endpoint or carrier subject tokens. OUTPUT: Normalized subject tokens.
    """
    return tuple('work' if word in _WORK_TERMS else word
                 for word in subject if word not in _ENDPOINT_CONNECTORS)


def documented_work_type(text):
    """PURPOSE: Recognize columns explicitly defined as types of assigned work.
    INPUT: Carrier Data Dictionary definition. OUTPUT: Whether the first clause names the work type.
    """
    return bool(re.match(r'\s*(?:the )?(?:type|kind) of (?:assigned )?work(?: assigned)?[.;:]',
                         text, re.I))


def _is_work_endpoint(definition, phase):
    """PURPOSE: Check whether a phase description refers to the work itself.
    INPUT: An occurrence clock's first clause and its independently recognized phase.
    OUTPUT: True for a work subject in a nominal milestone or an actor performing the work.
    """
    if _work_subject(_endpoint_subject(definition, phase)) == ('work',):
        return True
    noun = r'(?:work|task|job|operation)'
    first_clause = definition.split(';', 1)[0].strip().rstrip('.')
    if phase == 'start':
        return bool(re.fullmatch(
            rf'(?:time )?when (?:the )?[a-z]+ (?:began|started) (?:the )?(?:assigned )?{noun}',
            first_clause, re.I))
    return phase == 'complete' and bool(re.fullmatch(
        rf'(?:successful )?completion of (?:the )?(?:assigned )?{noun}', first_clause, re.I))


def documented_work_endpoints(table_text, clocks):
    """PURPOSE: Establish paired work-row endpoints before interpreting carrier clock candidates.
    INPUT: Public table definition and its (timestamp unit, clock definition) pairs. OUTPUT: Documented phases.
    """
    if not set(name_tokens(table_text)) & _WORK_TERMS:
        return frozenset()
    return frozenset(phase for unit, definition in clocks
                     if (phase := documented_phase(unit, definition)) and
                     _is_work_endpoint(definition, phase))


def _carrier_action(carrier, alpha, semantics, subject, *, paired_work_endpoint):
    """PURPOSE: Ground a carrier value as an action of the documented endpoint subject.
    INPUT: Carrier documentation, selector, supported meaning, and paired same-row endpoint evidence.
    OUTPUT: Base action, or None if the link or action is unsupported.
    """
    description = carrier.get('definition', '')
    domain = carrier.get('value_domain', {}).get(str(alpha['value']), {})
    documents_action = re.search(r'\b(?:business[- ]action|activity|operation|work type|action type)\b',
                                 description, re.I)
    carrier_subject = tuple(word for word in name_tokens(alpha['column'])
                            if word not in {'type', 'code', 'kind', 'category'})
    same_subject = (carrier_subject == subject or
                    (paired_work_endpoint and _work_subject(carrier_subject) == _work_subject(subject) == ('work',)))
    if not documents_action and not (semantics['status'] == 'supported' and same_subject):
        return None
    return _supported_action(domain, semantics)


def _supported_action(domain, semantics):
    """PURPOSE: Read an action label only when its meaning has independent support.
    INPUT: DD value-domain record and checked meaning receipt. OUTPUT: Action or None for unsupported labels.
    """
    if semantics['status'] != 'supported':
        return None
    action = domain.get('label') or semantics.get('code_meaning')
    if action and not re.search(r'\b(?:estimated?|planned|scheduled|expected)\b', action, re.I):
        return action
    return None


def endpoint_label(action, phase):
    """PURPOSE: Give independently established endpoints different canonical labels.
    INPUT: Supported activity meaning and optional phase. OUTPUT: Activity with its actual phase.
    """
    if phase is None:
        return action
    base = re.sub(r'\s+(?:completed|started|finished|ended|closed|start|complete|completion|finish|end|close)$',
                  '', action, flags=re.I)
    phase_word = {'issue': 'issued', 'start': 'started', 'complete': 'completed'}[phase]
    return f"{base} {phase_word}"


def _documented_carrier_action(unit, clock, carrier, meaning, table):
    """PURPOSE: Bind two explicit forms of public row-action evidence to an already recognized actual clock.
    INPUT: Scalar clock, carrier documentation, supported code meaning and table grain.
    OUTPUT: Grounded activity and reason, or None when the physical relationship is not stated.
    """
    if (unit.get('json_path') or len(unit['columns']) != 1
            or unit.get('confidence_basis') != 'explicit_dictionary'):
        return None
    clock_text = clock_assertion(clock.get('definition', ''))
    carrier_text = carrier.get('definition', '')
    grain = table.get('row_grain', '')
    if (re.match(r'(?i)^actual business time of the recorded transition\b', clock_text)
            and re.search(r'(?i)\blifecycle transition\b',carrier_text)
            and re.search(r'(?i)\bone (?:retained )?lifecycle transaction\b',grain)):
        return meaning, 'documented_transition_journal_clock'
    if (re.search(r'(?i)\bone (?:[\w-]+ ){0,4}report\b',grain)
            and re.search(r'(?i)\breport category\b',carrier_text)
            and re.search(r'(?i)\breport\b',meaning)):
        col = re.escape(unit['columns'][0])
        pair = re.search(rf'(?i)(?:^|[.;])\s*{col}\s+is\s+([^.;,]+)',carrier_text)
        if pair:
            phases = {'submission':'submitted','posting':'posted'}
            for phase, verb in phases.items():
                if (re.search(rf'(?i)\b{phase}\b',pair[1])
                        and re.match(rf'(?i)^actual (?:[\w-]+ ){{0,3}}{phase}\b',clock_text)):
                    subject = re.split(r'\bwith\b', meaning,maxsplit=1,flags=re.I)[0].strip()
                    return subject[:1].upper()+subject[1:]+' '+verb, 'documented_report_clock_scope'
    return None


def carrier_clock_relationship(unit, clock, carrier, alpha, resolution, statistic, *, work_endpoints=(), table=None):
    """PURPOSE: Independently validate one value/clock relationship.
    INPUT: Clock evidence, carrier selector, observed support and documented same-row work endpoints.
    OUTPUT: Auditable status, occurrence phase, optional canonical label and cited clock basis.
    """
    role = unit.get('semantic_role', 'unknown')
    phase = documented_phase(unit, clock.get('definition', ''))
    meaning = resolution['code_meaning']
    result = {'clock_role':role, 'phase':None, 'status':'unresolved',
              'reason':'clock_does_not_document_the_value_event', 'clock_evidence_id':clock.get('id')}
    if unit.get('row_value_scope') and role in {'scheduled_time','estimated_time'}:
        return {**result, 'status':'non_occurrence', 'reason':'represented_non_actual_time'}
    if role in {'scheduled_time','estimated_time','recorded_time','ingestion_time','non_event_time'}:
        return {**result, 'status':'excluded', 'reason':'documented_non_occurrence_role'}
    if documented_message_receipt_clock(clock.get('definition','')):
        return {**result, 'status':'independent_clock', 'reason':'separate_documented_message_receipt'}
    if resolution['status'] != 'supported':
        return {**result, 'reason': 'carrier_value_semantics_' + resolution['status']}
    if not occurrence_time_policy(unit)['eligible']:
        return result
    if unit.get('row_value_scope'):
        return {**result, 'status':'supported', 'label':meaning,
                'reason':'documented_value_scoped_represented_time'}
    lifecycle = carrier.get('code_lifecycle', {}).get(str(alpha.get('value')))
    if lifecycle is not None and (phase is None or phase not in lifecycle):
        return {**result, 'status': 'excluded', 'reason': 'documented_code_lifecycle_excludes_clock'}
    if phase:
        subject = _endpoint_subject(clock.get('definition', ''),phase)
        work_pair = {'start', 'complete'} <= set(work_endpoints)
        action = _carrier_action(carrier, alpha, resolution, subject, paired_work_endpoint=work_pair)
        if (not action and work_pair and phase in work_endpoints
                and _is_work_endpoint(clock.get('definition', ''), phase)
                and documented_work_type(carrier.get('definition', ''))):
            domain = carrier.get('value_domain', {}).get(str(alpha['value']), {})
            action = _supported_action(domain, resolution)
        if action:
            return {**result, 'status':'supported', 'phase':phase, 'label':endpoint_label(action, phase),
                    'reason':'documented_actual_action_endpoint'}
    if (resolution.get('candidates') or resolution.get('citations')) and (
            explicit := _documented_carrier_action(unit, clock, carrier, meaning, table or {})):
        label, reason = explicit
        return {**result, 'status':'supported', 'label':label, 'reason':reason,
                'citations':[{'evidence_id':carrier['id'], 'quote':carrier['definition']},
                             {'evidence_id':clock['id'], 'quote':clock['definition']}]}
    action_clock = documented_action_clock(clock_assertion(clock.get('definition', '')))
    activity_evidence = resolution['status'] == 'supported' and bool(resolution.get('candidates') or resolution.get('citations'))
    if action_clock and (activity_evidence or re.search(
            r'\b(?:event|activity|transition|action|operation)\b',carrier.get('definition',''),re.I)):
        return {**result, 'status':'supported', 'label':meaning,
                'reason':'documented_physical_row_action_time'}
    return result
