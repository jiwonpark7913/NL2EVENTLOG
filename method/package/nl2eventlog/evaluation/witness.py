"""Extraction scoring with row-specific SQL projection witnesses on disposable SQLite copies."""

from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta
from hashlib import sha256
import re
import sqlite3
from time import monotonic, perf_counter

from nl2eventlog.evaluation.source_matching import source_key
from nl2eventlog.evaluation.sqlite_evidence import QUERY_PREFIX
from nl2eventlog.evaluation.sqlite_output_lineage import has_row_limit
from nl2eventlog.common.sql_identifiers import quote_identifier as qi

CLOCK = re.compile(r'(\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:\d\d)?\Z')
_IDENTIFIER = r'"(?:[^"]|"")+"'
_LITERAL = r"'(?:[^']|'')+'"
_CASE_KEYS = re.compile(
    r'\A\s*WITH\s+entity_cases\s+AS(?=\s*\(\s*'
    rf'SELECT\s+json_array\({_LITERAL},{_LITERAL},json_array\('
    rf'json_array\(typeof\(ec\.(?P<key>{_IDENTIFIER})\),ec\.(?P=key)\)\)\)'
    rf'\s+AS\s+case_id\s+FROM\s+{_IDENTIFIER}\s+ec\s*\)\s*,\s*raw_event_rows\s+AS\s*\()',
    re.IGNORECASE,
)


def replay_sql(sql):
    """PURPOSE: Materialize a deterministic, unordered single-key Case CTE, when present.
    INPUT: Original compiled or direct SQL. OUTPUT: Evaluator-only SQL and applicable optimization.
    """
    if not isinstance(sql, str) or sqlite3.sqlite_version_info < (3, 35):
        return sql, False
    candidate, count = _CASE_KEYS.subn('WITH entity_cases AS MATERIALIZED', sql, count=1)
    return candidate, bool(count)


def projection_rows(connection, sql, replays=None, *, triples=False, strict_triples=False):
    """PURPOSE: Replay a saved event-log projection within a bounded, read-only SQL authorizer.
    INPUT: SQLite connection and one SELECT/WITH. OUTPUT: Row dictionaries with source and clock metadata.
    """
    def select_only(action, *_details):
        """PURPOSE: Allow only query actions. INPUT: SQLite authorizer action. OUTPUT: SQL permission."""
        return (sqlite3.SQLITE_OK if action in {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ,
                                              sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
                else sqlite3.SQLITE_DENY)

    query, optimized = (sql, False) if triples else replay_sql(sql)
    started = perf_counter()
    receipt = {'case_cte_materialized': optimized, 'status': 'completed'}
    deadline = monotonic() + 20
    connection.set_authorizer(select_only)
    connection.set_progress_handler(lambda: int(monotonic() > deadline), 10000)
    try:
        cursor = connection.execute(query)
        names = [field[0] for field in cursor.description or ()]
        required = {'case_id', 'activity', 'timestamp'}
        if not triples:
            required.update(('source_table', 'source_record_id'))
        if (len(names) != len(set(names)) or not required <= set(names)
                or (strict_triples and tuple(names) != ('case_id', 'activity', 'timestamp'))):
            raise ValueError('Invalid projection witness schema')
        return [dict(zip(names, values, strict=True)) for values in cursor]
    except sqlite3.Error as error:
        receipt['status'] = 'timeout' if getattr(error, 'sqlite_errorcode', None) == sqlite3.SQLITE_INTERRUPT else 'sql_error'
        raise
    except ValueError:
        receipt['status'] = 'invalid_projection'
        raise
    finally:
        receipt['seconds'] = perf_counter() - started
        if replays is not None:
            replays.append(receipt)
        connection.set_authorizer(None)
        connection.set_progress_handler(None, 0)


def _typed_output_value(value):
    """PURPOSE: Compare projection values without coercing different SQLite storage classes.
    INPUT: SQLite scalar or saved JSON array. OUTPUT: Hashable value and type.
    """
    if isinstance(value, (tuple, list)):
        return 'array', tuple(map(_typed_output_value, value))
    return type(value).__name__, value


def output_id(row):
    """PURPOSE: Match projection receipts without relying on SQLite row order.
    INPUT: Saved or replayed output row. OUTPUT: Raw Case, label, declared source and discriminator identity.
    """
    fields = (row.get('case_id'), row.get('activity'), row.get('source_table'), row.get('source_record_id'),
              row.get('source_timestamp_column') or row.get('timestamp_raw_column'),
              row.get('timestamp_day_column'), row.get('timestamp_clock_column'),
              row.get('timestamp_json_path'), row.get('occurrence_key'),
              row.get('source_occurrence_id'), row.get('source_event_definition_id'))
    return tuple(map(_typed_output_value, fields))


def projected_instant(row, evaluator):
    """PURPOSE: Normalize a witness projection with the registered clock convention.
    INPUT: Replayed row and shared evaluator. OUTPUT: Comparable instant, or None for unsupported witness forms.
    """
    return evaluator.projected_timestamp(row)


def witness_cell(source):
    """PURPOSE: Locate a physical clock behind one or more repeat discriminators.
    INPUT: Verified source occurrence. OUTPUT: Typed table/row/clock coordinate.
    """
    return source.table, source.record, source.column


def witness_statements(evaluator, predictions):
    """PURPOSE: Bind candidate witness cells to their typed SQLite primary keys.
    INPUT: Validated prediction event and saved output pairs. OUTPUT: SQL updates and original scalar clock values.
    """
    cells = {}
    for row, event in predictions:
        if (not event.source or row.get('timestamp_json_path') or row.get('timestamp_day_column')
                or row.get('timestamp_clock_column')):
            continue
        source = event.source
        cell = witness_cell(source)
        if cell in cells:
            continue
        table, primary, columns = evaluator.locators.tables[source.table.casefold()]
        if source.column in primary or source.column.casefold() not in columns:
            continue
        predicate = ' AND '.join(f'typeof({qi(key)})=? AND {qi(key)} COLLATE BINARY IS ?'
                                 for key in primary)
        args = tuple(component for pair in source.record for component in pair)
        target = f'{qi(table)} WHERE {predicate}'
        original, = evaluator.connection.execute(f'SELECT {qi(source.column)} FROM {target}', args).fetchone()
        if isinstance(original, str) and (match := CLOCK.fullmatch(original)):
            cells[cell] = (f'UPDATE {qi(table)} SET {qi(source.column)}=? WHERE {predicate}',
                             args, match[1], match[2] or '')
    return cells


def marker(base, suffix, position, trial, *, seconds=False):
    """PURPOSE: Generate mutually distinct marker values for independent causal replays.
    INPUT: Original timestamp prefix/offset, cell ordinal and trial. OUTPUT: Valid SQLite ISO timestamp.
    """
    if seconds:
        value = datetime.fromisoformat('2091-01-01T00:00:00') + timedelta(seconds=position * 2 + trial * 1000000)
        return value.isoformat(sep=base[10]) + suffix
    # Preserve the original date and second for queries that filter on date/time.
    return f'{base}.{trial}{position:08d}{suffix}'


def witnessed_projection(evaluator, sql, predictions, replays=None):
    """PURPOSE: Prove which row/column supplies each claimed output timestamp.
    INPUT: Saved SQL and its normalized rows. OUTPUT: Multiplicity of positively witnessed output identities.
    """
    if not sql or not QUERY_PREFIX.match(sql):
        return Counter()
    try:
        replay = projection_rows(evaluator.connection, sql, replays)
        input_bag = Counter((output_id(row), _typed_output_value(row.get('timestamp')), event.timestamp)
                            for row, event in predictions)
        replay_bag = Counter((output_id(row), _typed_output_value(row.get('timestamp')),
                              projected_instant(row, evaluator)) for row in replay)
        if input_bag != replay_bag:
            if replays:
                replays[-1]['projection_disagrees'] = True
            return Counter()
        identities = Counter(map(output_id, replay))
        cells = witness_statements(evaluator, predictions)
        snapshot = evaluator.connection.serialize()
    except (sqlite3.Error, ValueError, TypeError, AttributeError):
        return Counter()

    proven = Counter()
    for seconds in (False, True):
        intersection = None
        for trial in (1, 2):
            with closing(sqlite3.connect(':memory:')) as scratch:
                try:
                    scratch.deserialize(snapshot)
                    values = mark_cells(scratch, cells, trial, seconds)
                    rows = projection_rows(scratch, sql, replays)
                    if Counter(map(output_id, rows)) != identities:
                        break
                    emitted = Counter((output_id(row), projected_instant(row, evaluator)) for row in rows)
                    owners, marked = {}, []
                    for row, event in predictions:
                        cell = witness_cell(event.source) if event.source else None
                        if cell not in values:
                            continue
                        instant = projected_instant(dict(row, timestamp=values[cell]), evaluator)
                        owners.setdefault(instant, set()).add(cell)
                        marked.append((output_id(row), instant))
                    markers = Counter((identity, instant) for identity, instant in marked
                                      if instant is not None and len(owners[instant]) == 1)
                    supported = Counter()
                    for (identity, instant), count in (emitted & markers).items():
                        if instant is not None:
                            supported[identity] += count
                    intersection = supported if intersection is None else intersection & supported
                except (sqlite3.Error, ValueError, TypeError):
                    break
        else:
            proven |= intersection or Counter()
        if sum(proven.values()) == sum(event.source is not None for _, event in predictions):
            break
    return proven





def mark_cells(scratch, cells, trial, seconds):
    """PURPOSE: Apply distinct probes exclusively to a disposable database snapshot.
    INPUT: Scratch SQLite, typed cell updates, trial and marker mode. OUTPUT: Cell-to-marker values.
    """
    values = {}
    for position, (cell, (sql, args, base, suffix)) in enumerate(cells.items(), 1):
        value = marker(base, suffix, position, trial, seconds=seconds)
        if scratch.execute(sql, (value, *args)).rowcount == 1:
            values[cell] = value
    scratch.execute('PRAGMA query_only=ON')
    return values


def triple_id(row):
    """PURPOSE: Compare Direct output with the saved SQL using SQLite-typed values.
    INPUT: Three-column event-log row. OUTPUT: Typed Case, label and original timestamp.
    """
    return tuple(_typed_output_value(row.get(field)) for field in ('case_id', 'activity', 'timestamp'))


def direct_witnesses(evaluator, sql, predictions, gold, reference_table, replays):
    """PURPOSE: Reconstruct scalar-clock witnesses for unmodified three-column Direct SQL.
    INPUT: Saved Direct rows, independent candidate coordinates and replay ledger.
    OUTPUT: Positive (coordinate, activity, output) counts, eligible Gold clocks and replay integrity.
    """
    if not sql:
        return Counter(), set(), False
    try:
        replay = projection_rows(evaluator.connection, sql, replays, triples=True, strict_triples=True)
    except (sqlite3.Error, ValueError, TypeError):
        return Counter(), None if replays[-1]['status'] in {'timeout', 'sql_error'} else set(), False
    if Counter(triple_id(row) for row, _ in predictions) != Counter(map(triple_id, replay)):
        replays[-1]['projection_disagrees'] = True
        return Counter(), set(), False

    reads, binding = evaluator.lineage_plan(sql)
    clocks = evaluator.output_lineage(sql).get('timestamp', ())
    if clocks and None not in clocks:
        reads = {(part.table, part.name, 'main') for origin in clocks for part in origin.columns}
    elif binding and binding[2].get('timestamp', '').startswith("'"):
        return Counter(), set(), True
    case_status, _ = evaluator.direct_case_evidence(sql, reference_table)
    if False in case_status:
        replays[-1]['case_lineage_conflict'] = True
    if case_status == {False}:
        return Counter(), set(), True
    candidates = [event for event in gold
                  if reads is None or (event.source.table.casefold(), event.source.column.casefold(), 'main') in reads]
    eligible = {event.source for event in candidates}
    if case_status != {True}:
        replays[-1]['case_lineage_unverified'] = True
        return Counter(), eligible, True
    if not clocks or None in clocks:
        replays[-1]['clock_lineage_unverified'] = True
        return Counter(), eligible, True
    if not candidates:
        return Counter(), eligible, True
    if has_row_limit(sql):
        replays[-1]['clock_probe_row_selection_unverified'] = True
        return Counter(), eligible, True
    cells = witness_statements(evaluator, (({}, event) for event in candidates if not event.source.occurrence))
    if not cells:
        return Counter(), eligible, True
    by_cell = {witness_cell(event.source): event for event in candidates if not event.source.occurrence}
    by_event = defaultdict(Counter)
    for row, event in predictions:
        if event.case is not None and event.timestamp is not None and event.activity:
            by_event[event.case, event.activity, event.timestamp][triple_id(row)] += 1
    initial_bag = Counter(map(triple_id, replay))
    initial_identities = Counter(triple_id(row)[:2] for row in replay)
    cases = {key[0]: event.case for row, event in predictions if event.case is not None
             for key in (triple_id(row),)}
    snapshot = evaluator.connection.serialize()
    proven = Counter()
    for seconds in (False, True):
        intersection = None
        for trial in (1, 2):
            with closing(sqlite3.connect(':memory:')) as scratch:
                try:
                    scratch.deserialize(snapshot)
                    marks = mark_cells(scratch, cells, trial, seconds)
                    rows = projection_rows(scratch, sql, replays, triples=True, strict_triples=True)
                except (sqlite3.Error, ValueError, TypeError):
                    break
                if Counter(triple_id(row)[:2] for row in rows) != initial_identities:
                    break
                owners = defaultdict(list)
                for cell, value in marks.items():
                    instant = evaluator.direct_timestamp(value, sql)
                    if instant is not None:
                        owners[instant].append(cell)
                supported, restored = Counter(), Counter()
                remaining = {key: counts.copy() for key, counts in by_event.items()}
                # Tied output spellings represent distinct bag entries; consume them deterministically.
                for row in sorted(rows, key=lambda row: repr(triple_id(row))):
                    instant = evaluator.direct_timestamp(row['timestamp'], sql)
                    choices = owners.get(instant, ())
                    raw = triple_id(row)
                    case = cases.get(raw[0])
                    if len(choices) != 1 or case is None:
                        restored[raw] += 1
                        continue
                    reference = by_cell[choices[0]]
                    label = row['activity']
                    bucket = remaining.get((case, label, reference.timestamp))
                    if not bucket:
                        restored[raw] += 1
                        continue
                    original = next(iter(bucket))
                    bucket[original] -= 1
                    if not bucket[original]:
                        del bucket[original]
                    supported[(case, reference.source, reference.timestamp), label, original] += 1
                    restored[original] += 1
                if restored != initial_bag:
                    break
                intersection = supported if intersection is None else intersection & supported
        else:
            proven |= intersection or Counter()
        if proven.total() >= len(predictions):
            break
    # Each normalized original output slot is available once, even across marker strategies.
    available = Counter(triple_id(row) for row, _ in predictions)
    result = Counter()
    for key, count in proven.items():
        used = min(count, available[key[2]])
        if used:
            result[key] = used
            available[key[2]] -= used
    return result, eligible, True



def reviewed_direct_witnesses(evaluator, sql, predictions, table, records, automatic, eligible, replays):
    """PURPOSE: Admit independently reviewed supports for an unchanged Direct output.
    INPUT: Original SQL and rows, evaluator-only review keyed by SQL hash, prior proof and eligible clocks.
    OUTPUT: Independently replayed positive witnesses bounded by the original output multiset.
    """
    review = records.get(sha256(sql.encode()).hexdigest()) if sql else None
    if not review or review.get('verdict') != 'verified':
        return Counter()
    if not review.get('review_id') or not str(review.get('rationale', '')).strip():
        raise ValueError('Reviewed witness requires a decision and binding rationale')
    auxiliary = review['auxiliary_sql']
    rows = projection_rows(evaluator.connection, auxiliary, replays)
    projected = Counter(map(triple_id, rows))
    original = Counter(triple_id(row) for row, _ in predictions)
    if projected - original:
        raise ValueError('Reviewed witness projects events not emitted by the original SQL')
    pairs = [(row, replace(evaluator.event(row, None, table, auxiliary)[0],
                           case=evaluator.direct_case(row.get('case_id'), auxiliary, table)))
             for row in rows]
    witnessed = witnessed_projection(evaluator, auxiliary, pairs, replays)
    covered = Counter()
    for (coordinate, label, raw), count in automatic.items():
        original[raw] -= count
        covered[coordinate, label, raw] += count
    results = Counter()
    for row, event in pairs:
        if (coordinate := source_key(event)) is None or (eligible is not None and event.source not in eligible):
            continue
        identity = output_id(row)
        raw = triple_id(row)
        bucket = (coordinate, event.activity, raw)
        if not witnessed[identity]:
            continue
        witnessed[identity] -= 1
        if covered[bucket]:
            covered[bucket] -= 1
        elif original[raw]:
            results[bucket] += 1
            original[raw] -= 1
    return results
