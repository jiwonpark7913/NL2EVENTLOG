"""Normalize and score final event logs independently of their generation method."""

from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date
from functools import lru_cache
import json
import sqlite3

from nl2eventlog.common.sqlite_key_codec import decode_key_value
from nl2eventlog.evaluation.source_matching import Event, Source
from nl2eventlog.evaluation.sqlite_evidence import SQLiteEvaluation
from nl2eventlog.common.attribution_policy import declared_foreign_key_groups, has_unique_key
from nl2eventlog.common.sql_identifiers import quote_identifier as qi
from nl2eventlog.common.timestamp_policy import EPOCH_UNITS, timestamp_order

SQLITE_TYPES = {str: 'text', int: 'integer', float: 'real', bytes: 'blob'}
OUTPUT_FIELDS = frozenset(('case_id', 'activity', 'timestamp'))
TIMESTAMP_POLICY_VERSION = 'registered-clock-v2'


def typed_key(values):
    """PURPOSE: Keep SQLite storage type and value in Case and source identities.
    INPUT: Ordered SQLite scalar values. OUTPUT: Hashable typed key, or None for unsupported or null values.
    """
    values = tuple(values)
    if not values or any(type(value) not in SQLITE_TYPES for value in values):
        return None
    return tuple((SQLITE_TYPES[type(value)], value) for value in values)


def decoded_id(value):
    """PURPOSE: Decode serialized composite identifiers without changing an ordinary scalar.
    INPUT: A raw Case or source ID. OUTPUT: Decoded array, or the original value.
    """
    if isinstance(value, str) and value.startswith('['):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def key_options(raw):
    """PURPOSE: Retain literal text keys even when they resemble JSON.
    INPUT: Raw scalar or serialized key. OUTPUT: Candidate representations, preserving type and whitespace.
    """
    decoded = decoded_id(raw)
    if isinstance(decoded, (list, tuple)):
        options = [tuple(map(decode_key_value, decoded))]
        if isinstance(raw, str):
            options.insert(0, (raw,))
        return [value for value in options if typed_key(value) is not None]
    return [(raw,)] if typed_key((raw,)) is not None else []


def clock_value(value, zone, encoding=None, *, day=None, clock=None):
    """PURPOSE: Compare the evidenced clock at its recorded resolution.
    INPUT: Raw timestamp, independently registered timezone/encoding and optional split components.
    OUTPUT: Exact instant, local-time or calendar-day key, or None for uncomparable values.
    """
    if day is None and clock is None and encoding not in EPOCH_UNITS and (
            isinstance(value, str) or (encoding == 'compact' and type(value) is int)):
        try:
            return ('calendar_day', date.fromisoformat(str(value).strip()).toordinal())
        except ValueError:
            pass
    instant = timestamp_order(value, zone, encoding, day=day, clock=clock, source_precision=True)
    if instant[0] == 1:
        return (1, zone or '', instant[2])
    return instant if instant[0] == 0 else None


def clock_locator(row):
    """PURPOSE: Resolve the clock coordinate shared by scoring and replay.
    INPUT: Saved, replayed or reference source fields.
    OUTPUT: Physical columns, registry unit and optional JSON path.
    """
    column = row.get('source_timestamp_column') or row.get('timestamp_raw_column')
    day, time = row.get('timestamp_day_column'), row.get('timestamp_clock_column')
    path = row.get('timestamp_json_path')
    columns = (day, time) if day or time else (column,)
    unit = columns[0] if len(columns) == 1 and not path else json.dumps([columns, path], separators=(',', ':'))
    return columns, unit, path


def projected_clock(value, zone, encoding, *, split=False):
    """PURPOSE: Normalize the emitted value, including a packed date and time.
    INPUT: SQLite output value and registered clock convention. OUTPUT: Comparable clock key or None.
    """
    if split:
        parts = decoded_id(value)
        if not isinstance(parts, (list, tuple)) or len(parts) != 2 or None in parts:
            return None
        return clock_value(value, zone, encoding, day=parts[0], clock=parts[1])
    return clock_value(value, zone, encoding)


class OccurrenceNormalizer(SQLiteEvaluation):
    """Validate typed Case IDs, clock units and physical source claims on the benchmark database."""

    def __init__(self, connection, timezone_name, *, alternate_keys=(), derived_keys=(), reviewed_keys=(), clock_specs=None):
        """PURPOSE: Bind the evaluator to independent query-level reference evidence.
        INPUT: Read-only SQLite, zone, approved alternate-key bindings and optional clock specifications.
        OUTPUT: Shared verifier with bounded proof caches.
        """
        super().__init__(connection, timezone_name)
        self.zone = timezone_name
        self.alternate_keys = {(table.casefold(), tuple(c.casefold() for c in columns))
                               for table, columns in alternate_keys}
        self.clock_specs = clock_specs or {}
        self.derived_keys = {}
        for spec in derived_keys:
            table, columns, values = self.verify_derived_key(spec)
            self.derived_keys.setdefault(table, {})[columns] = values
        for table, columns, sql in reviewed_keys:
            columns = tuple(columns)
            self.derived_keys.setdefault(table, {})[columns] = self.reviewed_key(table, columns, sql)

    def reviewed_key(self, table, columns, sql):
        """PURPOSE: Validate a fixed same-entity derivation, including any registered joined key source.
        INPUT: Canonical table, alternate ordered columns and trusted evaluator SQL. OUTPUT: Complete typed PK map.
        """
        _, primary, _ = self.locators.tables[table.casefold()]
        targets = {typed_key(row) for row in self.connection.execute(
            f'SELECT {",".join(map(qi, primary))} FROM {qi(table)}'
        )}
        pairs = [(typed_key(row[:len(columns)]), typed_key(row[len(columns):]))
                 for row in self.connection.execute(sql)]
        mapping = dict(pairs)
        if (None in mapping or len(mapping) != len(pairs) or len(mapping) != len(targets)
                or set(mapping.values()) != targets):
            raise ValueError(f'Reviewed Case key is not a full typed bijection: {table}/{columns}')
        return mapping

    def verify_derived_key(self, spec):
        """PURPOSE: Validate an independently registered, lossless same-table derivation.
        INPUT: Ordered alias columns and trusted reference source transformations. OUTPUT: Typed key-to-PK map.
        """
        table, primary, names = self.locators.tables[spec['table'].casefold()]
        columns = tuple(spec['columns'])
        expressions = []
        for part in spec['expressions']:
            column = qi(names[part['source_column'].casefold()])
            if part['function'] == 'identity':
                expressions.append(column)
            elif part['function'] == 'sqlite_date':
                expressions.append(f'date({column})')
            else:
                raise ValueError('Unsupported independently registered Case key derivation')
        if not primary or not columns or len(set(columns)) != len(columns) or len(columns) != len(expressions):
            raise ValueError('Malformed derived Case key registration')
        expressions.extend(map(qi, primary))
        mappings, canonical = {}, set()
        for row in self.connection.execute('SELECT ' + ', '.join(expressions) + ' FROM ' + qi(table)):
            key = typed_key(row[:len(columns)])
            target = typed_key(row[len(columns):])
            if key is None or target is None or key in mappings or target in canonical:
                raise ValueError(f'Derived Case key is not one-to-one over its registered entity table: {table}/{columns}')
            mappings[key] = target
            canonical.add(target)
        return table, columns, mappings

    @lru_cache(maxsize=1024)
    def is_unique_key(self, table, columns):
        """PURPOSE: Require an actual full unique constraint for an approved alternative.
        INPUT: Canonical table and ordered key columns. OUTPUT: Whether a full, non-expression unique index proves the key.
        """
        return has_unique_key(self.connection, table, columns)

    @lru_cache(maxsize=65536)
    def bound_rows(self, table, columns, key, fields):
        """PURPOSE: Read by exact SQLite storage type and binary value, without SQL affinity coercion.
        INPUT: Schema names, typed key and projected columns. OUTPUT: Up to two matching records.
        """
        if key is None or len(columns) != len(key):
            return ()
        predicates = ' AND '.join(f'typeof({qi(c)}) = ? AND {qi(c)} COLLATE BINARY = ?' for c in columns)
        parameters = [item for binding in key for item in binding]
        projection = ', '.join(map(qi, fields))
        sql = f'SELECT {projection} FROM {qi(table)} WHERE {predicates} LIMIT 2'
        return tuple(map(tuple, self.connection.execute(sql, parameters)))

    @lru_cache(maxsize=1024)
    def direct_case_evidence(self, sql, reference_table):
        """PURPOSE: Classify every projected Case origin without assigning a domain from its value.
        INPUT: Saved SQL and target Case entity used for comparison. OUTPUT: Branch classifications and usable keys.
        """
        domain = reference_table.casefold()
        target = self.locators.tables.get(domain)
        origins = self.output_lineage(sql).get('case_id', (None,))
        if not target or not target[1]:
            return frozenset({None}), frozenset()
        table, primary, names = target
        accepted = {tuple(c.casefold() for c in primary): primary}
        for name, cols in self.alternate_keys:
            if name == domain and all(col in names for col in cols):
                actual = tuple(names[col] for col in cols)
                if self.is_unique_key(table, actual):
                    accepted[cols] = actual

        statuses, keys = set(), set()
        for origin in origins:
            if origin is None or origin.transformed:
                statuses.add(None)
                continue
            first = origin.columns[0]
            source, source_primary, source_names = self.locators.tables[first.table]
            columns = tuple(column.name for column in origin.columns)
            parent_keys = set()
            other_identity = False
            for group in declared_foreign_key_groups(self.connection, source):
                if tuple(child.casefold() for child, _ in group['columns']) != columns:
                    continue
                parent = group['parent_table'].casefold()
                remote = tuple(col.casefold() if col else None for _, col in group['columns'])
                if parent == domain and remote in accepted:
                    parent_keys.add((accepted[remote], origin.packed, False))
                elif parent != domain:
                    other_identity = True
            if first.table == domain and columns in accepted:
                parent_keys.add((accepted[columns], origin.packed, False))
            if first.table == domain:
                actual = tuple(names[col] for col in columns)
                if actual in self.derived_keys.get(table, {}):
                    parent_keys.add((actual, origin.packed, True))
            if parent_keys:
                statuses.add(True)
                keys.update(parent_keys)
            elif other_identity or (first.table != domain and (
                columns == tuple(col.casefold() for col in source_primary)
                or self.is_unique_key(source, tuple(source_names[col] for col in columns))
            )):
                statuses.add(False)
            else:
                statuses.add(None)
        return frozenset(statuses), frozenset(keys)

    def direct_case_domain(self, sql, reference_table):
        """PURPOSE: Require agreement across projected Case origins.
        INPUT: Saved SQL and target Case entity. OUTPUT: True, False, or unresolved.
        """
        statuses, _ = self.direct_case_evidence(sql, reference_table)
        return next(iter(statuses)) if len(statuses) == 1 else None

    def direct_case(self, raw, sql, reference_table):
        """PURPOSE: Resolve an actual Case value using only its projection's proven key bases.
        INPUT: Original SQL scalar and output projection. OUTPUT: Unique canonical typed Case or None.
        """
        statuses, keys = self.direct_case_evidence(sql, reference_table)
        if statuses != {True}:
            return None
        table, primary, _ = self.locators.tables[reference_table.casefold()]
        candidates = set()
        for columns, packed, derived in keys:
            decoded = decoded_id(raw) if packed else (raw,)
            if not isinstance(decoded, (list, tuple)) or len(decoded) != len(columns):
                continue
            key = typed_key(decoded)
            if key is None:
                continue
            if derived:
                match = self.derived_keys[table][columns].get(key)
                if match is not None:
                    candidates.add(match)
            else:
                rows = self.bound_rows(table, columns, key, primary)
                candidates.update(typed_key(row) for row in rows)
        return (table, next(iter(candidates))) if len(candidates) == 1 else None

    @lru_cache(maxsize=1024)
    def direct_clock_conventions(self, sql):
        """PURPOSE: Bind Direct projected clocks to the source-aware registry.
        INPUT: Saved SQL with scalar or packed clock lineage.
        OUTPUT: All evidenced combinations of zone, encoding and clock shape.
        """
        origins = self.output_lineage(sql).get('timestamp', ())
        if not origins or None in origins:
            return ((self.zone, None, False),)
        conventions = set()
        for origin in origins:
            first = origin.columns[0]
            table, _, names = self.locators.tables[first.table]
            columns = tuple(names[col.name] for col in origin.columns)
            split = origin.packed and len(columns) == 2
            unit = json.dumps([columns, None], separators=(',', ':')) if split else columns[0]
            spec = self.clock_specs.get((table, unit), {})
            conventions.add((spec.get('timezone', self.zone), spec.get('encoding'), split))
        return tuple(conventions)

    def direct_timestamp(self, value, sql):
        """PURPOSE: Apply the shared comparison contract to a Direct timestamp.
        INPUT: Original SQLite timestamp and saved SQL. OUTPUT: Comparable key or None.
        """
        keys = {projected_clock(value, zone, encoding, split=split)
                for zone, encoding, split in self.direct_clock_conventions(sql)}
        return next(iter(keys)) if len(keys) == 1 else None

    def projected_timestamp(self, row):
        """PURPOSE: Compare source-aware output or replay with one registered clock convention.
        INPUT: Projected timestamp and its source locator. OUTPUT: Comparable key or None.
        """
        columns, unit, _ = clock_locator(row)
        spec = self.clock_specs.get((row.get('source_table'), unit), {})
        return projected_clock(row.get('timestamp'), spec.get('timezone', self.zone),
                               spec.get('encoding'), split=len(columns) == 2)

    def direct_event(self, row, sql, reference_table):
        """PURPOSE: Normalize only the three columns actually emitted by original Direct SQL.
        INPUT: Saved row, original SELECT and reference entity. OUTPUT: Event without an asserted source.
        """
        case = self.direct_case(row.get('case_id'), sql, reference_table)
        return Event(case, str(row.get('activity') or ''), self.direct_timestamp(row.get('timestamp'), sql), None)

    @lru_cache(maxsize=1024)
    def competing_case_keys(self, sql, reference_table):
        """PURPOSE: Find independently declared other objects behind a possibly ambiguous projection.
        INPUT: Original SQL and canonical Case table. OUTPUT: Typed lookup domains for ambiguity checks.
        """
        reads, _ = self.lineage_plan(sql)
        domain = reference_table.casefold()
        if reads is None:
            return frozenset((table, key) for name, (table, key, _) in self.locators.tables.items()
                             if name != domain and key)
        by_table = defaultdict(set)
        for table, column, schema in reads:
            if schema == 'main':
                by_table[table].add(column)
        domains = set()
        for name, columns in by_table.items():
            if name not in self.locators.tables:
                continue
            table, key, _ = self.locators.tables[name]
            if name != domain and key:
                domains.add((table, key))
            for reference in declared_foreign_key_groups(self.connection, table):
                parent = reference['parent_table'].casefold()
                group = reference['columns']
                if parent != domain and parent in self.locators.tables and all(
                        child.casefold() in columns and target for child, target in group):
                    domains.add((self.locators.tables[parent][0], tuple(target for _, target in group)))
        return frozenset(domains)

    def case(self, raw, metadata, reference_table, *, reference=False, source_sql=None):
        """PURPOSE: Resolve verified Case representations without comparing ET to a target ET.
        INPUT: Output ID, optional pipeline metadata, reference Case table and trusted Gold flag.
        OUTPUT: Reference table and typed PK or None, with the evidence status.
        """
        schema = self.locators.tables.get(reference_table.casefold())
        if not schema or not schema[1]:
            return None, 'case_domain_unverified'
        table, primary, names = schema
        metadata = metadata or {}
        population = metadata.get('population') or {}
        decoded = decoded_id(raw)
        mapped = isinstance(decoded, list) and len(decoded) == 3 and isinstance(decoded[2], list)
        if mapped:
            et, namespace, fields = decoded
            maps = [item for item in population.get('maps', ())
                    if (item.get('identity_scope_id') or item.get('namespace_id')) == namespace
                    and str(item.get('table', '')).casefold() == table.casefold()]
            # A valid literal TEXT PK may itself have the shape of a wrapper.
            if not metadata and isinstance(raw, str):
                literal = self.bound_rows(table, primary, typed_key((raw,)), primary)
                if len(literal) == 1:
                    return (table, typed_key(literal[0])), 'case_domain_only_et_unverified'
            if (len(maps) != 1 or et != population.get('entity_type_id')
                    or metadata.get('entity_type_id', et) != et or maps[0].get('entity_type_id', et) != et):
                return None, 'case_domain_unverified'
            if not all(isinstance(item, list) and len(item) == 2 for item in fields):
                return None, 'case_key_invalid'
            key = typed_key(decode_key_value(item[1]) for item in fields)
            if key is None or [kind for kind, _ in key] != [item[0] for item in fields]:
                return None, 'case_key_invalid'
            registered_columns = tuple(maps[0].get('key_columns', primary))
            validation = maps[0].get('validation') or {}
            derived = self.derived_keys.get(table, {}).get(registered_columns)
            if derived is not None:
                if not (validation.get('executed') and validation.get('status') == 'pass' and key in derived):
                    return None, 'case_alternate_key_unverified'
                return (table, derived[key]), 'case_alternate_key_verified'
            columns = tuple(names.get(str(col).casefold()) for col in registered_columns)
            if None in columns:
                return None, 'case_key_invalid'
            if columns != primary and (
                (table.casefold(), tuple(c.casefold() for c in columns)) not in self.alternate_keys
                or not (validation.get('executed') and validation.get('status') == 'pass')
                or not self.is_unique_key(table, columns)
            ):
                return None, 'case_alternate_key_unverified'
            rows = self.bound_rows(table, columns, key, primary)
            if len(rows) != 1:
                return None, 'case_key_unresolved'
            return (table, typed_key(rows[0])), (
                'case_namespace_verified' if columns == primary else 'case_alternate_key_verified'
            )

        claimed_table = metadata.get('table')
        if claimed_table and claimed_table.casefold() != table.casefold():
            return None, 'case_domain_unverified'
        options = [typed_key(values) for values in key_options(raw)]
        candidates = {primary}
        if not reference:
            for domain, columns in self.alternate_keys:
                if domain == table.casefold() and all(col in names for col in columns):
                    actual = tuple(names[col] for col in columns)
                    if self.is_unique_key(table, actual):
                        candidates.add(actual)
        primary_keys = {typed_key(row) for key in options for row in self.bound_rows(table, primary, key, primary)}
        keys = primary_keys | {typed_key(row) for columns in candidates - {primary} for key in options
                               for row in self.bound_rows(table, columns, key, primary)}
        if not reference:
            keys |= {derived[key] for derived in self.derived_keys.get(table, {}).values()
                     for key in options if key in derived}
        if len(keys) != 1:
            return None, 'case_key_unresolved'
        if not reference and not claimed_table and self.direct_case_domain(source_sql, table) is not True:
            if any(self.bound_rows(other, columns, key, columns)
                   for other, columns in self.competing_case_keys(source_sql, table) for key in options):
                return None, 'case_domain_collision_unverified'
        resolution = 'case_domain_only_et_unverified' if primary_keys else 'case_alternate_key_verified'
        return (table, next(iter(keys))), resolution

    def event(self, row, metadata, reference_table, sql=None, *, reference=False, source_key_encoding=None):
        """PURPOSE: Couple Case, activity, time and independently verified source while keeping evidence separate.
        INPUT: Raw prediction or Gold row and its SQL. OUTPUT: Canonical Event and diagnostic states.
        """
        case, domain = self.case(row.get('case_id'), metadata, reference_table, reference=reference, source_sql=sql)
        table_name = row.get('source_table')
        schema = self.locators.tables.get(table_name.casefold()) if isinstance(table_name, str) else None
        columns, unit, path = clock_locator(row)
        spec = self.clock_specs.get((table_name, unit), {})
        zone = spec.get('timezone', self.zone)
        encoding = spec.get('encoding')
        timestamp = self.projected_timestamp(row)
        issue, source, lineage = 'missing_source_fields', None, 'lineage_unverified'
        if schema and all(isinstance(col, str) for col in columns) and timestamp is not None:
            source, issue, lineage = self.verified_source(row, schema, columns, unit, path, timestamp,
                                                          zone, encoding, sql, spec, source_key_encoding)
        diagnostics = {'case': domain, 'locator': issue or 'locator_verified', 'lineage': lineage}
        return Event(case, str(row.get('activity') or ''), timestamp, source, issue), diagnostics

    def verified_source(self, row, schema, columns, unit, path, timestamp, zone, encoding, sql, spec, source_key_encoding):
        """PURPOSE: Verify the full PK, clock unit and value, and remove sources with proven lineage contradictions.
        INPUT: Schema-resolved locator, normalized timestamp and SQL. OUTPUT: Source or None, source issue and lineage status.
        """
        table, primary, names = schema
        normalized = tuple(names.get(column.casefold()) for column in columns)
        if not primary or None in normalized:
            return None, 'unverifiable_source_key_or_clock', 'lineage_unverified'
        if (row.get('source_timestamp_column') and row.get('timestamp_raw_column')
                and row['source_timestamp_column'] != row['timestamp_raw_column']):
            return None, 'conflicting_source_columns', 'lineage_unverified'
        raw_key = row.get('source_record_id')
        decoded = decoded_id(raw_key)
        if source_key_encoding in {'sqlite_scalar', 'legacy_cast_text'}:
            if not isinstance(decoded, list) or len(decoded) != len(primary):
                return None, 'source_record_unresolved', 'lineage_unverified'
            if source_key_encoding == 'legacy_cast_text':
                matching = self.compiler_source_rows(table, primary, tuple(decoded), normalized) if all(
                    isinstance(value, str) for value in decoded) else ()
            else:
                key = typed_key(map(decode_key_value, decoded))
                occurrence_id = decoded_id(row.get('source_occurrence_id'))
                if (key is None or not isinstance(occurrence_id, list) or len(occurrence_id) != 3
                        or occurrence_id[0] != table or not isinstance(occurrence_id[1], list)
                        or typed_key(map(decode_key_value, occurrence_id[1])) != key
                        or not isinstance(occurrence_id[2], str) or not occurrence_id[2]):
                    return None, 'invalid_compiled_occurrence_id', 'lineage_unverified'
                matching = self.bound_rows(table, primary, key, (*primary, *normalized))
        else:
            records = (record for key in key_options(raw_key)
                       for record in self.bound_rows(table, primary, typed_key(key), (*primary, *normalized)))
            matching = tuple({typed_key(record[:len(primary)]): record for record in records}.values())
        if len(matching) != 1:
            return None, 'source_record_unresolved', 'lineage_unverified'
        stored, = matching
        values = stored[len(primary):]
        occurrence = row.get('occurrence_key')
        if occurrence not in (None, '') and (
            spec.get('occurrence_field') is None
            or not self.verify_discriminator(table, primary, stored, occurrence, spec)
        ):
            return None, 'unverified_occurrence_discriminator', 'lineage_unverified'
        if path:
            try:
                (token,) = self.connection.execute('SELECT ? -> ?', (values[0], path)).fetchone()
                source_time = clock_value(json.loads(token, parse_float=str), zone, encoding)
            except (TypeError, ValueError, sqlite3.Error):
                source_time = None
        elif len(normalized) == 2:
            source_time = clock_value(values, zone, encoding, day=values[0], clock=values[1])
        else:
            source_time = clock_value(values[0], zone, encoding)
        if source_time != timestamp:
            return None, 'source_clock_disagrees', 'lineage_unverified'
        source = Source(table, typed_key(stored[:len(primary)]),
                        normalized[0] if len(normalized) == 1 and not path else unit,
                        '' if occurrence in (None, '') else typed_key((occurrence,)))
        if len(normalized) == 1 and not path:
            lineage = self.lineage(sql, source)
        else:
            reads, _ = self.lineage_plan(sql)
            lineage = ('lineage_mismatch' if reads is not None and any(
                (table.casefold(), col.casefold(), 'main') not in reads for col in normalized
            ) else 'lineage_unverified')
        if lineage == 'lineage_mismatch':
            return None, 'source_lineage_disagrees', lineage
        return source, '', lineage

    @lru_cache(maxsize=65536)
    def compiler_source_rows(self, table, primary, values, columns):
        """PURPOSE: Undo the pinned compiler's textual source-PK export by re-reading the actual record.
        INPUT: Known compiler source tuple, source table, full PK and clock columns.
        OUTPUT: At most two typed records with an identical SQLite CAST output. Case IDs do not use this adapter.
        """
        if len(primary) != len(values):
            return ()
        select = ', '.join(map(qi, (*primary, *columns)))
        where = ' AND '.join(f'CAST({qi(column)} AS TEXT) COLLATE BINARY = ?' for column in primary)
        return tuple(map(tuple, self.connection.execute(f'SELECT {select} FROM {qi(table)} WHERE {where} LIMIT 2', values)))

    def verify_discriminator(self, table, primary, stored, occurrence, spec):
        """PURPOSE: Require independent source evidence for a declared repeat discriminator.
        INPUT: Table, stored PK, claimed discriminator and approved source column. OUTPUT: Exact source-value comparison.
        """
        schema_names = self.locators.tables[table.casefold()][2]
        field = schema_names.get(spec['occurrence_field'].casefold())
        if field is None:
            return False
        records = self.bound_rows(table, primary, typed_key(stored[:len(primary)]), (field,))
        return len(records) == 1 and typed_key(records[0]) == typed_key((occurrence,))


