"""Score frozen native EEG and PI artifacts on independently reviewed semantics."""

from collections import defaultdict
from functools import lru_cache
from types import SimpleNamespace
import json
import re
import sqlite3
from time import monotonic

from nl2eventlog.evaluation.airlineflow_references import ENTITY_ALIASES, PRIMARY_KEYS, EventReference, RuleReference, entity_words
from nl2eventlog.evaluation.component_labels import ActivityPolicy, label_key
from nl2eventlog.evaluation.occurrences import typed_key
from nl2eventlog.common.carrier_values import carrier_key
from nl2eventlog.common.attribution_policy import (
    attribution_adjacency, database_path_issues, documented_reference_roles, reference_exists_sql,
)
from nl2eventlog.common.entity_population import supports_role_scope
from nl2eventlog.common.event_clock import NON_OCCURRENCE_ROLES
from nl2eventlog.common.sql_identifiers import quote_identifier as qi

AXES = ('entity_types', 'event_definitions', 'attribution')
PI_FACETS = ('case_notion', 'case_scope', 'activity_selection', 'event_definition_selection',
             'attribution_and_role')


def ratio(correct, total):
    """PURPOSE: Preserve zero denominators as N/A. INPUT: Count and denominator. OUTPUT: Metric receipt."""
    return {'matched': correct, 'denominator': total, 'value': correct / total if total else None}


def index(items):
    """PURPOSE: Resolve local links within one artifact. INPUT: Native graph elements. OUTPUT: ID lookup."""
    return {item['id']: item for item in items if item.get('id')}


@lru_cache(maxsize=256)
def typed_domain(keys):
    """PURPOSE: Compare projected keys without Python's implicit INTEGER/REAL equality.
    INPUT: Immutable set of independently witnessed SQLite key tuples. OUTPUT: Their typed key set.
    """
    return frozenset(map(typed_key, keys))


def path_role(path):
    """PURPOSE: Resolve the meaning of a stored role edge independently of path IDs.
    INPUT: Native path with role witnesses and oriented joins. OUTPUT: Role, unscoped, or ambiguous.
    """
    evidence = [path.get('case_role') or {}, (path.get('role_validation') or {}).get('reference') or {}]
    steps = [*path.get('joins', ()), (path.get('role_scope') or {}).get('step')]
    roles = set()
    for step in filter(None, steps):
        side = [(step.get('left_table'), step.get('left_columns', ())),
                (step.get('right_table'), step.get('right_columns', ()))]
        roles.update(role for table, columns in side if table == 'turnarounds'
                     for role in ('inbound', 'outbound') if f'{role}_id' in columns)
    roles.update(role for proof in evidence for role in ('inbound', 'outbound')
                 if role in entity_words(proof.get('role')).split())
    return next(iter(roles)) if len(roles) == 1 else ('ambiguous' if roles else 'none')


def entity_match(prediction, reference, db, *, terms=None):
    """PURPOSE: Evaluate a reviewed business entity, its grain, and its identification rule.
    INPUT: Native ET, Case descriptor, pinned DB and optional independently reviewed terms.
    OUTPUT: Correct, incorrect, or unreviewed.
    """
    population = prediction.get('population') or {}
    maps = population.get('maps', ())
    if len(maps) != 1:
        # Multi-representation entities and unrecognized ET variants need an independent review.
        return None
    mapping, = maps
    if mapping.get('table') != reference.table:
        return False
    terms = {entity_words(term) for term in (ENTITY_ALIASES[reference.entity] if terms is None else terms)}
    name = entity_words(prediction.get('business_meaning') or prediction.get('name'))
    grain = entity_words(prediction.get('instance_granularity'))
    competing = {term for concept, aliases in ENTITY_ALIASES.items()
                 if concept != reference.entity for term in aliases} - terms
    if name in competing or grain in competing:
        return False
    if name not in terms:
        return None
    if grain in {'flight number', 'flight number across dates', 'flight service number'}:
        return False
    if grain not in terms:
        return None if grain else False
    proof = mapping.get('validation') or {}
    if not proof.get('executed') or proof.get('status') != 'pass' or mapping.get('scope', 'all_rows') != 'all_rows':
        return False
    columns = tuple(mapping.get('key_columns', ()))
    if columns == reference.key:
        sql = f'SELECT {",".join(map(qi, columns))} FROM {qi(reference.table)}'
        rows = [tuple(row) for row in db.execute(sql)]
        return bool(rows) and all(None not in row for row in rows) and len(set(rows)) == len(rows)
    approved = PRIMARY_KEYS.get(reference.table, {}).get(columns)
    if approved:
        pairs = [tuple(row) for row in db.execute(approved)]
        width = len(columns)
        return (bool(pairs) and all(None not in row for row in pairs)
                and len({row[:width] for row in pairs}) == len(pairs)
                and {row[width:] for row in pairs} == {
                    tuple(row) for row in db.execute(
                        f'SELECT {",".join(map(qi, reference.key))} FROM {qi(reference.table)}'
                    )
                })
    return False


def event_signature(definition):
    """PURPOSE: Read the event binding's physical semantics without comparing internal identifiers.
    INPUT: Native ED. OUTPUT: Source, identity, clock and row predicate, or None if outside supported forms.
    """
    time = definition.get('occurrence_time_source') or {}
    columns = tuple(time.get('columns') or definition.get('timestamp_columns') or ())
    if len(columns) != 1 or time.get('json_path') or time.get('day_column') or time.get('clock_column'):
        return None
    alpha, selection = definition.get('alpha') or {}, definition.get('row_selection') or {}
    kind = selection.get('kind')
    if kind == 'equals':
        predicate = (selection.get('column'), selection.get('value'))
    elif kind in (None, 'all', 'all_rows', 'none'):
        predicate = (alpha.get('column'), alpha.get('value')) if alpha.get('kind') == 'value' else (None, None)
    elif kind in {'in', 'one_of'} and len(selection.get('values', ())) == 1:
        predicate = (selection.get('column'), selection['values'][0])
    else:
        return None
    if alpha.get('kind') == 'value' and (
            predicate[0] != alpha.get('column') or carrier_key(predicate[1]) != carrier_key(alpha.get('value'))):
        return None
    return definition.get('source_table'), tuple(definition.get('source_row_key') or ()), columns[0], *predicate


class ComponentScorer:
    """Compare graph elements and query interpretations on one pinned database."""

    def __init__(self, db, catalog, graph, *, reviewed_attribute_fields=(),
                 reviewed_events=(), reviewed_entities=()):
        """PURPOSE: Prepare DB-level benchmark scope and per-graph evidence indexes.
        INPUT: Read-only SQLite, independent catalog, graph and independently reviewed ET, ED and attribute evidence.
        OUTPUT: Reusable offline comparators.
        """
        self.db, self.catalog = db, catalog
        graph = graph or {}
        self.case_scopes = tuple({'kind': 'reference_role', 'role': item['role'], 'step': item['step']}
                                 for item in documented_reference_roles(
                                     attribution_adjacency(graph.get('relationships', ())),
                                     graph.get('data_dictionary') or {}
                                 ).values())
        self.reviewed_attribute_fields = frozenset(reviewed_attribute_fields)
        self.reviewed_entities = {item['table']: item for item in reviewed_entities}
        self.reviewed_events = {(
            item['table'], tuple(item['key']), item['clock'], item.get('carrier'), carrier_key(item.get('value')),
            label_key(item['label'])
        ): item['correct'] for item in reviewed_events}
        self.entities = index(graph.get('entity_types', ()))
        self.events = index(graph.get('event_definitions', ()))
        self.paths = index(graph.get('attribution_paths', ()))
        self.paths_by_pair = defaultdict(list)
        for path_id, path in self.paths.items():
            self.paths_by_pair[path.get('event_definition_id'), path.get('to')].append(path_id)
        self.references = {qid: catalog.request(qid) for qid in sorted(catalog.queries)}
        self.event_match = lru_cache(maxsize=None)(self.event_match)
        self.pi_source = lru_cache(maxsize=None)(self.pi_source)
        self.path_pairs = lru_cache(maxsize=None)(self.path_pairs)
        self.path_replay_failures = {}
        self.matching_entities = lru_cache(maxsize=None)(self.matching_entities)
        activity_names = {event for reference in self.references.values() for event in reference.activities}
        self.policy = ActivityPolicy(activity_names, catalog.aliases({}))

    def activity(self, definition):
        """PURPOSE: Resolve an ED's activity under the shared alias policy.
        INPUT: Native ED. OUTPUT: Reviewed Activity, or None for unresolved wording.
        """
        return self.policy.resolve(self.raw_activity(definition))[0]

    @staticmethod
    def raw_activity(definition):
        """PURPOSE: Retain the label as presented for evidence-bound PI review.
        INPUT: Native ED. OUTPUT: Exact raw activity expression.
        """
        semantics = definition.get('activity_semantics') or {}
        return definition.get('activity_label') or definition.get('activity') or semantics.get('event_label') or ''

    def event_match(self, identifier, expected):
        """PURPOSE: Test an ED's business activity, source, predicate and documented actual clock.
        INPUT: Local ED ID and independent event reference. OUTPUT: Semantic equivalence on the fixture.
        """
        return (self.pi_source(identifier, expected) == expected
                and self.activity(self.events[identifier]) == expected.activity)

    def attribute_as_activity(self, definition):
        """PURPOSE: Recognize independently adjudicated attribute fields used as the Activity source.
        INPUT: Generated ED. OUTPUT: True only for literal-derived activities from a reviewed attribute field.
        """
        alpha = definition.get('alpha') or {}
        return alpha.get('kind') == 'value' and (
            definition.get('source_table'), alpha.get('column')) in self.reviewed_attribute_fields

    def path_pairs(self, path_id, table, source_key, target_key):
        """PURPOSE: Recheck the stored path's actual attribution on the fixture in read-only SQLite.
        INPUT: Saved path, source identity columns and target identity. OUTPUT: Set of structured PK pairs or None.
        """
        path = self.paths.get(path_id) or {}
        projection = path.get('case_map') or {}
        sql = projection.get('map_sql')
        if (path.get('validation_status') != 'valid' or path.get('from_table') != table
                or tuple(projection.get('source_event_key_columns', ())) != source_key
                or tuple(projection.get('case_key_fields', ())) != target_key
                or not isinstance(sql, str) or not re.match(r'\s*(?:SELECT|WITH)\b', sql, re.I)):
            return None
        deadline = monotonic() + 10
        self.db.set_progress_handler(lambda: int(monotonic() > deadline), 10000)
        try:
            cursor = self.db.execute(sql, projection.get('map_parameters', ()))
            if tuple(item[0] for item in cursor.description) != ('source_event_id', 'case_id'):
                return None
            pairs = []
            for source, target in cursor:
                source, target = json.loads(source), json.loads(target)
                if (not isinstance(source, list) or len(source) != len(source_key) or None in source
                        or not isinstance(target, list) or len(target) != len(target_key) or None in target):
                    return None
                pairs.append((tuple(source), tuple(target)))
            unique = frozenset(pairs)
            return unique if len(unique) == len(pairs) else None
        except sqlite3.Error as error:
            self.path_replay_failures[path_id, table, source_key, target_key] = (
                'path_replay_time_limit' if getattr(error, 'sqlite_errorcode', None) == sqlite3.SQLITE_INTERRUPT
                else 'path_replay_error')
            return None
        except (TypeError, ValueError):
            return None
        finally:
            self.db.set_progress_handler(None, 0)

    def compatible_path(self, identifier, selected, entity_id, reference, rule, *, replay_failures=None):
        """PURPOSE: Check whether an eligible attribution path has the required case domain and role.
        INPUT: Local IDs, independent query rule and optional dict for replay failures.
        OUTPUT: Witnessed pairs or None. Adds resource and SQL failures to the supplied dict.
        """
        path = self.paths.get(identifier) or {}
        if path.get('event_definition_id') != selected or path.get('to') != entity_id:
            return None
        role = path_role(path)
        # A direct Flight mapping is also usable under an independently selected outbound Flight population.
        allowed = {rule.role}
        if reference.scope is not None and rule.role == reference.scope.role:
            allowed.add('none')
        if role not in allowed:
            return None
        entity = self.entities.get(entity_id, {})
        mappings = (entity.get('population') or {}).get('maps', ())
        target_key = tuple(mappings[0].get('key_columns', ())) if len(mappings) == 1 else reference.key
        pairs = self.path_pairs(identifier, rule.event.table, rule.event.key, target_key)
        if pairs is None and replay_failures is not None:
            problem = self.path_replay_failures.get((identifier, rule.event.table, rule.event.key, target_key))
            if problem is not None:
                replay_failures[identifier] = problem
        if pairs is not None and target_key != reference.key:
            derivation = PRIMARY_KEYS.get(reference.table, {}).get(target_key)
            if not derivation:
                return None
            keys = {typed_key(row[:-1]): (row[-1],) for row in self.db.execute(derivation)}
            if any(typed_key(target) not in keys for _, target in pairs):
                return None
            pairs = frozenset((source, keys[typed_key(target)]) for source, target in pairs)
        event = self.pi_source(selected, rule.event)
        if event is None or pairs is None or not {typed_key(source) for source, _ in pairs} <= typed_domain(
                self.catalog.footprint(event)):
            return None
        population = typed_domain(reference.population)
        if reference.scope is not None:
            return frozenset(pair for pair in pairs if typed_key(pair[1]) in population)
        return pairs if all(typed_key(target) in population for _, target in pairs) else None

    def covers_rule(self, reference, rule, entity_id, event_ids, selected_paths=None, *, qid=None):
        """PURPOSE: Check the union of independently compatible ED/path assignments for one rule.
        INPUT: Authored rule, candidate EDs and optional exact PI paths. A qid enables frozen semantic reviews.
        OUTPUT: Contributing ED IDs if their union equals the required typed assignment relation.
        """
        union, matched = set(), set()
        for event_id in event_ids:
            if qid is not None and self.pi_event(qid, event_id, rule.event) is not True:
                continue
            if qid is None and not self.event_match(event_id, rule.event):
                continue
            ids = (selected_paths.get(event_id, ()) if selected_paths is not None
                   else self.paths_by_pair[event_id, entity_id])
            pairs = [self.compatible_path(path, event_id, entity_id, reference, rule) for path in ids]
            if selected_paths is not None and any(value is None or not value <= rule.pairs for value in pairs):
                continue
            compatible = [value for value in pairs if value and value <= rule.pairs]
            if compatible:
                union.update(set().union(*compatible))
                matched.add(event_id)
        return matched if union == rule.pairs else set()

    def scope_correct(self, pi, reference):
        """PURPOSE: Compare the structural Case restriction independently of event output.
        INPUT: Saved scope record and independently authored population/reference role.
        OUTPUT: Correctness of binding and complete Case population, including Cases with no events.
        """
        scope = pi.get('case_scope')
        if reference.scope is None:
            return scope is None and pi.get('case_population_policy') in (
                None, 'all_identifiable_entities_in_selected_ET')
        if not isinstance(scope, dict) or scope.get('kind') != 'reference_role':
            return False
        step = scope.get('step') or {}
        expected = reference.scope
        if (step.get('direction') != 'parent_to_child'
                or step.get('left_table') != reference.table
                or tuple(step.get('left_columns', ())) != reference.key
                or step.get('right_table') != expected.child_table
                or tuple(step.get('right_columns', ())) != expected.child_key
                or pi.get('case_population_policy') not in (None, 'reference_role')):
            return False
        role = entity_words(expected.role)
        name = entity_words(reference.entity)
        if entity_words(scope.get('role')) not in (role, f'{role} {name}', f'{role} {name}s'):
            return False
        try:
            if database_path_issues(self.db, [step]):
                return False
            predicate = reference_exists_sql('c', [step])
            projection = ','.join(f'c.{qi(key)}' for key in reference.key)
            rows = self.db.execute(f'SELECT {projection} FROM {qi(reference.table)} c WHERE {predicate}')
            return frozenset(map(tuple, rows)) == reference.population
        except (KeyError, ValueError, sqlite3.Error):
            return False

    def matching_entities(self, reference):
        """PURPOSE: Cache graph ET matches across repeated query interpretations.
        INPUT: Authored Case descriptor. OUTPUT: IDs of semantically verified ETs.
        """
        return frozenset(identifier for identifier, entity in self.entities.items()
                         if entity_match(entity, reference, self.db) is True)

    def pi_source(self, identifier, expected):
        """PURPOSE: Verify structural and typed occurrence compatibility independent of Activity names.
        INPUT: Candidate ED and authored occurrence. OUTPUT: Comparable candidate source reference or None.
        """
        definition = self.events.get(identifier, {})
        signature = event_signature(definition)
        if not signature or signature[:3] != (expected.table, expected.key, expected.clock):
            return None
        time = definition.get('occurrence_time_source') or {}
        semantics = definition.get('activity_semantics') or {}
        if (self.attribute_as_activity(definition)
                or time.get('role') in {'scheduled', 'estimated', 'posting', 'recording'}
                or time.get('semantic_role') in NON_OCCURRENCE_ROLES
                or semantics.get('occurrence_status') not in (None, 'supported')
                or definition.get('extraction_status') not in (None, 'executable')):
            return None
        if signature[3] == expected.carrier and carrier_key(signature[4]) == carrier_key(expected.value):
            return expected
        # A different discriminator cannot stand in for the authored carrier via snapshot overlap.
        if not signature[3] or expected.carrier is not None:
            return None
        alternative = EventReference(expected.activity, *signature)
        try:
            actual = self.catalog.footprint(alternative)
            if actual and actual <= self.catalog.footprint(expected):
                return alternative
        except (ValueError, sqlite3.Error):
            return None
        return None

    def pi_event(self, qid, identifier, expected):
        """PURPOSE: Separate reviewed semantic choices from unknown or incorrect business wording.
        INPUT: Query and local ED IDs, authored source event. OUTPUT: Confirmed, rejected or unreviewed facet evidence.
        """
        source = self.pi_source(identifier, expected)
        if source is None:
            return False
        definition = self.events[identifier]
        # Frozen query-specific review may supersede general aliases for an explicit distinction.
        reviewed = [item['verdict'] for item in self.catalog.queries[qid].get('pi_activity_reviews', ())
                    if item['gold'] == expected.activity and item['predicted'] == self.raw_activity(definition)
                    and item['source_table'] == expected.table and item['clock'] == expected.clock
                    and (item.get('carrier_column'), carrier_key(item.get('carrier_value')))
                        == (source.carrier, carrier_key(source.value))]
        verdicts = {'equivalent': True, 'non_equivalent': False, 'insufficient_evidence': None}
        if reviewed:
            return verdicts[reviewed[0]] if len(set(reviewed)) == 1 else None
        activity = self.activity(definition)
        return None if activity is None else activity == expected.activity

    def optional_events(self, qid, ids, prediction=None):
        """PURPOSE: Keep authored optional selections that have no observed occurrences.
        INPUT: Request, ED IDs and optional bound PI. OUTPUT: Approved ED IDs with no in-scope occurrences.
        """
        registered = self.catalog.queries[qid].get('optional_unobserved_events', ())
        if not registered:
            return set()
        optional = set()
        reference = self.references[qid]
        scoped = (prediction is not None and reference.scope is not None
                  and self.scope_correct(prediction, reference))
        for identifier in ids:
            definition = self.events.get(identifier, {})
            signature = event_signature(definition)
            if not signature or definition.get('extraction_status') not in (None, 'executable'):
                continue
            for item in registered:
                if signature[:4] != (item['table'], tuple(item['key']), item['clock'], item.get('carrier')):
                    continue
                if carrier_key(signature[4]) != carrier_key(item.get('value')) or self.activity(definition) != item['activity']:
                    continue
                expected = EventReference(item['activity'], *signature)
                if self.pi_source(identifier, expected) != expected:
                    continue
                if not self.catalog.footprint(expected):
                    optional.add(identifier)
                elif scoped:
                    case = prediction.get('case_notion_et_id')
                    paths = (prediction.get('verified_attribution_paths') or {}).get(identifier, ())
                    rule = RuleReference(expected, item.get('role', 'none'), frozenset())
                    if paths and all(self.compatible_path(path, identifier, case, reference, rule) == frozenset()
                                     for path in paths):
                        optional.add(identifier)
        return optional

    def pi(self, qid, prediction):
        """PURPOSE: Grade independent PI facets and separate unavailable EEG knowledge from wrong selection.
        INPUT: QID and saved PI. OUTPUT: Exact verdict, evidence facets, and query recoverability.
        """
        reference = self.references.get(qid)
        if reference is None:
            return {'status': 'reference_missing', 'exact': None, 'recoverability': None}
        entities = self.matching_entities(reference)
        recoverable = any(
            (reference.scope is None or any(
                supports_role_scope(self.entities[entity].get('population') or {}, scope['step'])
                and self.scope_correct({'case_scope': scope}, reference) for scope in self.case_scopes))
            and all(self.covers_rule(reference, rule, entity, self.events, qid=qid) for rule in reference.rules)
            for entity in entities
        )
        if not isinstance(prediction, dict):
            return {'status': 'pi_missing', 'exact': False,
                    'recoverability': recoverable, 'elements': dict.fromkeys(PI_FACETS, False)}
        identifier = prediction.get('case_notion_et_id')
        ids = set(prediction.get('selected_event_definition_ids') or ())
        optional = self.optional_events(qid, ids, prediction)
        required = ids - optional
        matches = [{event_id: self.pi_event(qid, event_id, rule.event) for event_id in required}
                   for rule in reference.rules]
        confirmed = [{event_id for event_id, verdict in group.items() if verdict is True} for group in matches]
        possible = [{event_id for event_id, verdict in group.items() if verdict is not False} for group in matches]
        required_activities = set(reference.activities)
        labels = {event_id: self.activity(self.events.get(event_id, {})) for event_id in required}
        # A known label can establish the Activity facet even with a wrong physical selection.
        # For a comparable source, the request-specific semantic verdict takes precedence.
        label_only = {event_id: label for event_id, label in labels.items() if label is not None and not any(
            self.pi_source(event_id, rule.event) is not None for rule in reference.rules
            if rule.event.activity == label)}
        activity_possible = (
            {rule.event.activity for rule, group in zip(reference.rules, possible, strict=True) if group}
            | set(label_only.values())
        )
        activity_confirmed = (
            {rule.event.activity for rule, group in zip(reference.rules, confirmed, strict=True) if group}
            | set(label_only.values())
        )
        contradicted_activity = any(
            label is not None and all(event_id not in group for group in possible)
            and (label not in required_activities or any(
                self.pi_source(event_id, rule.event) is not None for rule in reference.rules
                if rule.event.activity == label))
            for event_id, label in labels.items()
        )
        if contradicted_activity or not required_activities <= activity_possible:
            activity_correct = False
        elif not required_activities <= activity_confirmed or not required <= set(label_only).union(*confirmed):
            activity_correct = None
        else:
            activity_correct = True
        def covers_definitions(groups):
            """PURPOSE: Verify that selected EDs cover every observed source for each rule.
            INPUT: Sets of candidate IDs by rule. OUTPUT: True for complete selected ED coverage.
            """
            for rule, group in zip(reference.rules, groups, strict=True):
                authored = {source for source, _ in rule.pairs}
                sources = set().union(*(self.catalog.footprint(self.pi_source(event_id, rule.event))
                                        for event_id in group))
                if not group or not authored <= sources:
                    return False
            return set().union(*groups) == required

        definition_correct = (True if covers_definitions(confirmed)
                              else None if covers_definitions(possible) else False)

        path_ids = prediction.get('verified_attribution_paths') or {}
        attributed, potentially_attributed = [], []
        for rule in reference.rules:
            verified_union, possible_union = set(), set()
            matched, possible_ed = set(), set()
            for event_id in required:
                source = self.pi_source(event_id, rule.event)
                if source is None:
                    continue
                selected = path_ids.get(event_id) or ()
                failures = {}
                pairs = [self.compatible_path(path, event_id, identifier, reference, rule, replay_failures=failures)
                         for path in selected]
                if not pairs or any(pair is None and path not in failures for path, pair in zip(selected, pairs)):
                    continue
                combined = set().union(*(pair for pair in pairs if pair is not None))
                if not combined <= rule.pairs:
                    continue
                if failures:
                    sources = self.catalog.footprint(source)
                    combined.update(pair for pair in rule.pairs if pair[0] in sources)
                elif combined:
                    verified_union.update(combined)
                    matched.add(event_id)
                if combined:
                    possible_union.update(combined)
                    possible_ed.add(event_id)
            attributed.append(matched if verified_union == rule.pairs else set())
            potentially_attributed.append(possible_ed if possible_union == rule.pairs else set())
        notion = entity_match(self.entities[identifier], reference, self.db) if identifier in self.entities else False
        attribution = False
        if notion is not False and set(path_ids) - optional == required:
            if all(attributed) and set().union(*attributed) == required:
                attribution = notion
            elif all(potentially_attributed) and set().union(*potentially_attributed) == required:
                attribution = None
        elements = {'case_notion': notion, 'case_scope': self.scope_correct(prediction, reference),
                    'activity_selection': activity_correct, 'event_definition_selection': definition_correct,
                    'attribution_and_role': attribution}
        if False in elements.values():
            status, exact = 'incorrect', False
        elif None in elements.values():
            status, exact = 'unverified', None
        else:
            status, exact = 'correct', True
        return {'status': status, 'exact': exact, 'elements': elements, 'recoverability': recoverable}

    def eeg(self):
        """PURPOSE: Compare unique reviewed graph requirements to eligible generated elements.
        INPUT: All reviewed requests for the same database. OUTPUT: Per-axis Correctness and Coverage counts.
        """
        entities = {ref.table: ref for ref in self.references.values()}
        event_requests, path_requests = defaultdict(list), defaultdict(list)
        for qid, reference in self.references.items():
            for rule in reference.rules:
                event_requests[rule.event].append(qid)
                path_requests[reference.table, reference.scope, rule].append(qid)
        judged = {axis: {} for axis in AXES}
        covered = {axis: set() for axis in AXES}
        for identifier, entity in self.entities.items():
            table = entity.get('anchor_table')
            if table in entities:
                correct = entity_match(entity, entities[table], self.db)
            elif (review := self.reviewed_entities.get(table)) is not None:
                descriptor = SimpleNamespace(entity=review['terms'][0], table=table, key=tuple(review['key']))
                correct = entity_match(entity, descriptor, self.db, terms=review['terms'])
            else:
                continue
            if correct is None:
                continue
            judged['entity_types'][identifier] = correct
            if correct and table in entities:
                covered['entity_types'].add(table)
        event_matches, source_unions = set(), defaultdict(set)
        for identifier, event in self.events.items():
            if self.attribute_as_activity(event):
                judged['event_definitions'][identifier] = False
                continue
            signature = event_signature(event)
            if signature is None:
                continue
            key = (*signature[:4], carrier_key(signature[4]), label_key(self.raw_activity(event)))
            independent = self.reviewed_events.get(key)
            if independent is not None:
                candidate = EventReference(self.raw_activity(event), *signature)
                if self.pi_source(identifier, candidate) == candidate:
                    judged['event_definitions'][identifier] = independent
                if independent is False:
                    continue
            rejected = False
            for expected, qids in event_requests.items():
                source = self.pi_source(identifier, expected)
                if source is None:
                    continue
                for qid in qids:
                    verdict = self.pi_event(qid, identifier, expected)
                    if verdict is True:
                        event_matches.add((identifier, expected, qid))
                        source_unions[expected, qid].update(self.catalog.footprint(source))
                        judged['event_definitions'][identifier] = True
                    elif verdict is False and source == expected:
                        rejected = True
            if rejected:
                judged['event_definitions'].setdefault(identifier, False)
        covered['event_definitions'] = {expected for (expected, _), sources in source_unions.items()
                                        if sources == self.catalog.footprint(expected)}

        observed_paths = defaultdict(set)
        for identifier, path in self.paths.items():
            entity_id, event_id = path.get('to'), path.get('event_definition_id')
            table = (self.entities.get(entity_id) or {}).get('anchor_table')
            if entity_id not in judged['entity_types'] or event_id not in judged['event_definitions']:
                continue
            checked = correct = False
            failures = {}
            role = path_role(path)
            for key, qids in path_requests.items():
                case_table, scope, rule = key
                if table != case_table or not (role == rule.role or
                        (scope is not None and rule.role == scope.role and role == 'none')):
                    continue
                for qid in qids:
                    if (event_id, rule.event, qid) not in event_matches:
                        continue
                    checked = True
                    if not judged['entity_types'][entity_id]:
                        continue
                    pairs = self.compatible_path(identifier, event_id, entity_id, self.references[qid], rule,
                                                 replay_failures=failures)
                    if pairs and pairs <= rule.pairs:
                        correct = True
                        observed_paths[key, entity_id, qid].update(pairs)
            if checked and (correct or not failures):
                judged['attribution'][identifier] = correct
        covered['attribution'] = {key for (key, _, _), pairs in observed_paths.items() if pairs == key[2].pairs}
        generated = dict(entity_types=len(self.entities), event_definitions=len(self.events), attribution=len(self.paths))
        totals = dict(entity_types=len(entities), event_definitions=len(event_requests), attribution=len(path_requests))
        return {axis: {
            'correctness': ratio(sum(judged[axis].values()), len(judged[axis])),
            'coverage': ratio(len(covered[axis]), totals[axis]),
            'generated': generated[axis], 'assessed': len(judged[axis]),
            'confirmed_correct': sum(judged[axis].values()),
            'confirmed_incorrect': len(judged[axis]) - sum(judged[axis].values()),
            'unreviewed': generated[axis] - len(judged[axis]),
            'element_verdicts': judged[axis],
        } for axis in AXES}
