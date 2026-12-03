"""Evaluator-only contracts for the frozen AirlineFlow fixture."""

from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from hashlib import sha256
import json
import re

from nl2eventlog.evaluation.component_labels import label_key
from nl2eventlog.common.carrier_values import carrier_equality, carrier_key
from nl2eventlog.common.sql_identifiers import quote_identifier as qi

# Review source: canonical benchmark activities and the public DD occurrence definitions.
# These are lexical variants of the same activity and phase; no row matching was used.
ACTIVITY_ALIASES = {
    'Screening Start': ('Screening Started', 'Screening Begins', 'Screening Began'),
    'Screening Complete': ('Screening Completed', 'Screening Completion', 'Screening Finished'),
    'Boarding Start': ('Boarding Started', 'Boarding Begins', 'Boarding Began', 'Passenger Boarding Started'),
    'Boarding Close': ('Boarding Closed', 'Boarding Session Closed', 'Boarding Session Close', 'Passenger Boarding Closed'),
    'Handling Start': ('Handling Started', 'Handling Begins'),
    'Check-in Complete': ('Check-in Completed', 'Check-in Completion'),
    'Passenger Boarding Confirmed': ('Passenger Boarding Confirmation', 'Boarding Confirmed'),
    'Queue Entry': ('Queue Entered', 'Entered Queue'),
    'Scan Rejected': ('Rejected Scan', 'Scan Rejection'),
    'Bag Accepted': ('Baggage Accepted', 'Bag Acceptance', 'A bag has been accepted'),
    'Bag Loaded': ('Baggage Loaded', 'Bag Loading into Aircraft Hold', 'Bag Loaded into the Aircraft Hold',
                   'A bag has been loaded into the aircraft hold'),
    'In-block': ('Actual in-block',),
    'Off-block': ('Actual off-block',),
    'Aircraft Ready': ('Aircraft Readiness',),
    'Refuelling Start': ('Refueling Start', 'Refueling Started'),
    'Refuelling Complete': ('Refueling Complete', 'Refueling Completed'),
}

ENTITY_ALIASES = {
    'Boarding Session': ('boarding session', 'boarding sessions', 'flight boarding session'),
    'Handling Job': ('handling job', 'handling jobs', 'ground handling job', 'ground service job', 'turnaround job',
                     'ground handling work order'),
    'Turnaround': ('turnaround', 'turnarounds', 'aircraft turnaround', 'turnaround operation'),
    'Flight': ('flight', 'flights', 'flight operation', 'dated flight', 'flight instance', 'flight leg',
               'operating leg', 'dated operating leg', 'dated operating leg flight'),
    'Bag Leg': ('bag leg', 'bag legs', 'baggage leg', 'bag flight leg', 'checked bag flight leg',
                'baggage transport record'),
    'Passenger Leg': ('passenger leg', 'passenger legs', 'passenger flight leg', 'ticketed passenger leg',
                      'passenger flight leg ticketed segment'),
    'Security Visit': ('security visit', 'security visits', 'security screening visit', 'passenger security visit',
                       'security checkpoint visit', 'passenger visit to a security checkpoint'),
    'Ticket': ('ticket', 'tickets', 'passenger ticket', 'airline ticket'),
    'Booking': ('booking', 'bookings', 'reservation', 'passenger booking'),
}

# The approved same-entity derivations have the canonical PK in the final column.
FLIGHT_COLUMNS = ('flight_no', 'operating_date')
PASSENGER_COLUMNS = ('passenger_id', 'flight_id')
BAG_COLUMNS = ('bag_tag', 'flight_id')
TICKET_COLUMNS = ('ticket_id', 'flight_id')
PRIMARY_KEYS = {
    'flights': {FLIGHT_COLUMNS: 'SELECT flight_no,date(scheduled_offblock),flight_id FROM flights'},
    'passenger_legs': {
        PASSENGER_COLUMNS: 'SELECT t.passenger_id,l.flight_id,l.leg_id FROM passenger_legs l JOIN tickets t USING(ticket_id)',
        TICKET_COLUMNS: 'SELECT ticket_id,flight_id,leg_id FROM passenger_legs',
    },
    'bag_legs': {
        BAG_COLUMNS: 'SELECT b.bag_tag,l.flight_id,b.bag_leg_id FROM bag_legs b JOIN passenger_legs l USING(leg_id)',
    },
}

TURNAROUND = ('secondary', 'turnarounds', ('turn_id',), 'SELECT turn_id,outbound_id FROM turnarounds')
SESSION = ('diagnostic', 'boarding_sessions', ('session_id',), 'SELECT session_id,flight_id FROM boarding_sessions')
BAG = ('secondary', 'bag_legs', ('bag_tag',), 'SELECT bag_tag,bag_leg_id FROM bag_legs')
BAG_PASSENGER = ('diagnostic', 'passenger_legs', ('leg_id',), 'SELECT leg_id,bag_leg_id FROM bag_legs')
SECURITY_PASSENGER = ('secondary', 'passenger_legs', ('leg_id',), 'SELECT leg_id,visit_id FROM security_visits')
ALTERNATIVES = {
    'Q09': (TURNAROUND,), 'Q12': (TURNAROUND, SESSION),
    'Q51': (BAG, BAG_PASSENGER), 'Q52': (BAG, BAG_PASSENGER),
    'Q55': (SECURITY_PASSENGER,), 'Q56': (SECURITY_PASSENGER,),
}


@dataclass(frozen=True)
class EventReference:
    """One semantic activity with independently fixed source, clock and carrier predicate."""

    activity: str
    table: str
    key: tuple
    clock: str
    carrier: str | None
    value: str | int | float | None = field(compare=False)
    typed_value: tuple = field(init=False, repr=False)

    def __post_init__(self):
        """PURPOSE: Keep footprint cache keys distinct across SQLite storage classes.
        INPUT: Authored carrier literal. OUTPUT: Immutable typed equality and hash component.
        """
        object.__setattr__(self, 'typed_value', carrier_key(self.value))

    def footprint(self, db):
        """PURPOSE: Establish the occurrence domain independently of any prediction.
        INPUT: Read-only fixture SQLite. OUTPUT: Full source key set for the reviewed predicate and clock.
        """
        predicate = f'{qi(self.clock)} IS NOT NULL'
        if self.carrier:
            predicate += ' AND ' + carrier_equality(qi(self.carrier), self.value, operand='?')
        keys = ','.join(map(qi, self.key))
        return frozenset(map(tuple, db.execute(
            f'SELECT {keys} FROM {qi(self.table)} WHERE {predicate}', (self.value,) if self.carrier else ()
        )))


@dataclass(frozen=True)
class RuleReference:
    """A reference ED and its role-specific source-to-case assignment within a request."""

    event: EventReference
    role: str
    pairs: frozenset


@dataclass(frozen=True)
class ReferenceRoleScope:
    """A structural Case restriction defined by an oriented, role-specific reference."""

    role: str
    child_table: str
    child_key: tuple


# The frozen authored v1 rule format encodes this specific reference in scope_outbound.
AUTHORED_OUTBOUND_SCOPE = ReferenceRoleScope('outbound', 'turnarounds', ('outbound_id',))


def authored_case_scope(rules, constraint=AUTHORED_OUTBOUND_SCOPE):
    """PURPOSE: Decode a population restriction from frozen authored v1 extraction rules.
    INPUT: Authored rules and the physical reference encoded by scope_outbound.
    OUTPUT: Structural scope or None. A mixed or inconsistent explicit scope raises ValueError.
    """
    if not any(rule.get('scope_outbound') is True for rule in rules):
        return None
    def within_scope(rule):
        """PURPOSE: Verify either an explicit role filter or a direct role-key projection.
        INPUT: One authored branch. OUTPUT: Whether it implements the declared Case restriction.
        """
        if rule.get('role') != constraint.role:
            return False
        if rule.get('scope_outbound') is True:
            return True
        path = rule.get('path')
        table = path[-1][1] if path else rule.get('source_table')
        return table == constraint.child_table and (rule.get('case_key'),) == constraint.child_key

    if not all(within_scope(rule) for rule in rules):
        raise ValueError('Authored rules do not consistently implement the declared Case scope')
    return constraint


@dataclass(frozen=True)
class RequestReference:
    """Authored Case, activity and rule requirements, independent of the model."""

    entity: str
    table: str
    key: tuple
    population: frozenset
    scope: ReferenceRoleScope | None
    activities: tuple
    rules: tuple


class AirlineFlowReferences:
    """Read verified authored assets and derive a fixed evaluator scope for one database."""

    def __init__(self, db, root, freeze, scale):
        """PURPOSE: Bind an immutable evaluator bundle to the selected fixture variant.
        INPUT: SQLite, private bundle path, Dataset Freeze, scale. OUTPUT: Request and graph reference loader.
        """
        self.db, self.root, self.freeze = db, root, freeze
        self.scale = scale
        manifest = self.read(f'{scale}.json')
        if manifest['database_sha256'] != freeze['variants'][scale]['database_sha256']:
            raise ValueError('AirlineFlow reference bundle targets another database')
        self.queries = {item['qid']: item for item in manifest['queries']}
        self.authored_aliases = self.read('upstream_evaluation/approved_activity_aliases.json').get('Q02', {})
        self.requests = {}
        self.footprint = lru_cache(maxsize=None)(lambda event: event.footprint(self.db))

    def read(self, name):
        """PURPOSE: Load an evaluator artifact pinned in the unchanged Dataset Freeze.
        INPUT: Bundle-relative filename. OUTPUT: Verified JSON.
        """
        data = (self.root/name).read_bytes()
        if sha256(data).hexdigest() != self.freeze['evaluator_files'][name]:
            raise ValueError(f'Frozen AirlineFlow evaluator asset mismatch: {name}')
        return json.loads(data)

    def aliases(self, reference):
        """PURPOSE: Apply one activity policy to every arm and compatible request.
        INPUT: Registered per-query aliases. OUTPUT: Merged canonical-to-alias mapping.
        """
        merged = defaultdict(set)
        for catalog in (ACTIVITY_ALIASES, self.authored_aliases, reference.get('aliases', {})):
            for canonical, aliases in catalog.items():
                merged[canonical].update(aliases)
        return {canonical: sorted(aliases) for canonical, aliases in merged.items()}

    def request(self, qid):
        """PURPOSE: Compile a query interpretation reference from authored PI/ESpec and independent witness rows.
        INPUT: Registered qid. OUTPUT: Conceptual reference and its role-specific source-to-Case witness sets.
        """
        if qid in self.requests:
            return self.requests[qid]
        pi, spec = (self.read(f'gold/{qid}/{kind}.json') for kind in ('pi', 'espec'))
        if pi['case_identity'] != spec['case_identity'] or pi['query_id'] != qid or spec['query_id'] != qid:
            raise ValueError(f'Inconsistent AirlineFlow authored reference: {qid}')
        table, key = pi['case_identity']['table'], tuple(pi['case_identity']['key'])
        rows = [dict(row) for row in self.db.execute(self.queries[qid]['sql'])]
        by_event = defaultdict(set)
        for row in rows:
            event = (row['source_table'], row['source_timestamp_column'], row['activity'])
            by_event[event].add(((row['source_record_id'],), (row['case_id'],)))
        rules = []
        for rule in spec['rules']:
            carrier, value = rule.get('carrier_column'), rule.get('carrier_value')
            if carrier and value is None:
                # The authored Pilot format stores older carrier literals in the reviewed WHERE field.
                condition = re.fullmatch(r"\w+\." + re.escape(carrier) + r"\s*=\s*'([^']+)'", rule.get('where', ''))
                if not condition:
                    raise ValueError(f'Unsupported authored carrier predicate: {qid}/{rule["activity"]}')
                value = condition[1]
            event = EventReference(rule['activity'], rule['source_table'], (rule['source_row_key'],),
                                   rule['timestamp_column'], carrier, value)
            declared = rule.get('role', rule.get('case_scope', 'none'))
            role = next((role for role in ('inbound','outbound') if declared.startswith(role)), 'none')
            pairs = by_event[event.table, event.clock, event.activity]
            if not pairs or not {source for source, _ in pairs} <= self.footprint(event):
                raise ValueError(f'Authored AirlineFlow ED has missing or invalid source witnesses: {qid}/{event.activity}')
            rules.append(RuleReference(event, role, frozenset(pairs)))
        if set(pi['activities']) != {rule.event.activity for rule in rules}:
            raise ValueError(f'Authored activity selection differs from ESpec: {qid}')
        scope = authored_case_scope(spec['rules'])
        observed = frozenset((r['case_id'],) for r in rows)
        if len(observed) != pi['expected_case_count']:
            raise ValueError(f'Authored Case count differs from reference rows: {qid}')
        columns = ','.join(map(qi, key))
        population = frozenset(map(tuple, self.db.execute(f'SELECT {columns} FROM {qi(table)}')))
        if scope is not None:
            child_columns = ','.join(map(qi, scope.child_key))
            required = ' AND '.join(f'{qi(column)} IS NOT NULL' for column in scope.child_key)
            selected = frozenset(map(tuple, self.db.execute(
                f'SELECT {child_columns} FROM {qi(scope.child_table)} WHERE {required}')))
            if not selected <= population:
                raise ValueError(f'Authored role references unknown Cases: {qid}')
            population = selected
        if not observed <= population:
            raise ValueError(f'Gold events are outside the structural Case population: {qid}')
        self.requests[qid] = RequestReference(pi['case_entity'], table, key, population, scope,
                                               tuple(pi['activities']), tuple(rules))
        return self.requests[qid]


def entity_words(value):
    """PURPOSE: Normalize reviewed Case terms for comparison to native business-meaning fields.
    INPUT: A label or grain phrase. OUTPUT: Lower-case phrase without leading cardinality words.
    """
    words = label_key(value or '').split()
    while words and words[0] in {'one', 'each', 'per', 'a', 'an', 'individual'}:
        words.pop(0)
    return ' '.join(words)
