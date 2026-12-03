"""SQLite case, locator, output-contract and limited lineage evidence for the evaluator."""

from functools import lru_cache
from hashlib import sha256
import json
import re
import sqlite3
from time import monotonic

from nl2eventlog.evaluation.sqlite_provenance import SQLiteProvenance
from nl2eventlog.common.sql_identifiers import quote_identifier

IDENTIFIER = r'(?:[a-zA-Z_]\w*|"(?:""|[^"])+")'
SIMPLE_SELECT = re.compile(
    rf'\s*SELECT\s+(?P<projection>.+?)\s+FROM\s+(?P<table>{IDENTIFIER})'
    rf'(?:\s+(?:AS\s+)?(?P<alias>(?!WHERE\b){IDENTIFIER}))?'
    r'(?:\s+WHERE\s+[^;]+)?\s*;?\s*', re.I | re.S,
)
SIMPLE_FIELD = re.compile(
    rf'\s*(?P<value>(?:{IDENTIFIER}\s*\.\s*)?{IDENTIFIER}|\'(?:\'\'|[^\'])*\')'
    rf'\s+AS\s+(?P<name>{IDENTIFIER})\s*', re.I,
)
QUERY = re.compile(r'\s*(SELECT|WITH)\b', re.I)
# Only this grammar proves a case column origin in an aliased join. All other
# predicates or query shapes continue through the ordinary witness path.
_JOIN_SOURCE = re.compile(
    rf'(?:FROM|JOIN)\s+(?P<table>{IDENTIFIER})\s+(?:AS\s+)?(?P<alias>{IDENTIFIER})', re.I)
_QUALIFIED = rf'{IDENTIFIER}\s*\.\s*{IDENTIFIER}'
_JOIN_TAIL = re.compile(
    rf'FROM\s+{IDENTIFIER}\s+(?:AS\s+)?{IDENTIFIER}'
    rf'(?:\s+(?:INNER\s+)?JOIN\s+{IDENTIFIER}\s+(?:AS\s+)?{IDENTIFIER}'
    rf'\s+ON\s+{_QUALIFIED}\s*=\s*{_QUALIFIED})+\s*;?\s*', re.I)
REQUIRED_OUTPUT = frozenset(('case_id', 'activity', 'timestamp', 'source_table', 'source_record_id',
                             'source_timestamp_column', 'occurrence_key'))
FORMAT_ALIASES = {'source_tile': 'source_table'}


def unquote_identifier(value):
    """PURPOSE: Normalize an explicitly parsed SQLite identifier. INPUT: Raw token. OUTPUT: Unquoted case-folded token."""
    return value[1:-1].replace('""','"').casefold() if value.startswith('"') else value.casefold()


def simple_bindings(sql):
    """PURPOSE: Prove bindings only for a conservative single-table direct projection grammar.
    INPUT: Saved SQL. OUTPUT: Table/alias/projection, or None for joins, CTEs, unions, expressions or unsupported syntax.
    """
    if re.search(r'\b(?:UNION|INTERSECT|EXCEPT|JOIN|SELECT)\b|--|/\*', sql.lstrip()[6:], re.I):
        return None
    if not (match := SIMPLE_SELECT.fullmatch(sql)):
        return None
    fields = {}
    for item in match['projection'].split(','):
        if not (field := SIMPLE_FIELD.fullmatch(item)):
            return None
        name = unquote_identifier(field['name'])
        if name in fields:
            return None
        fields[name] = field['value']
    table = unquote_identifier(match['table'])
    return table, unquote_identifier(match['alias'] or match['table']), fields


def direct_column(expression, alias):
    """PURPOSE: Decode a direct projection. INPUT: Expression from simple_bindings. OUTPUT: Column or None."""
    if not expression or expression.startswith("'"):
        return None
    tokens = re.findall(IDENTIFIER, expression)
    names = list(map(unquote_identifier, tokens))
    if len(names) == 1 or (len(names) == 2 and names[0] == alias):
        return names[-1]
    return None


def direct_join_case_binding(sql):
    """PURPOSE: Resolve a direct Case column in a supported original aliased equijoin.
    INPUT: Saved SQL. OUTPUT: Physical table and column, or None when lineage cannot be established.
    """
    match = re.fullmatch(r'\s*SELECT\s+(?P<fields>.+?)\s+(?P<tail>FROM\s+.+)', sql, re.I | re.S)
    if not match or not _JOIN_TAIL.fullmatch(match['tail']):
        return None
    sources = [(unquote_identifier(m['alias']), unquote_identifier(m['table']))
               for m in _JOIN_SOURCE.finditer(match['tail'])]
    aliases = dict(sources)
    if len(aliases) != len(sources):
        return None
    fields = [SIMPLE_FIELD.fullmatch(field) for field in match['fields'].split(',')]
    if any(not field for field in fields):
        return None
    case = next((field['value'] for field in fields if unquote_identifier(field['name']) == 'case_id'), None)
    if not case or not re.fullmatch(_QUALIFIED, case):
        return None
    alias, column = map(unquote_identifier, re.findall(IDENTIFIER, case))
    return (aliases[alias], column) if alias in aliases else None


class SQLiteEvaluation:
    """Validate declared locators and case IDs against an already read-only connection."""

    def __init__(self, connection, timezone_name):
        """PURPOSE: Set up read-only evidence adapters. INPUT: SQLite connection and naive time zone. OUTPUT: Adapter."""
        self.connection = connection
        self.locators = SQLiteProvenance(connection, timezone_name)




    @lru_cache(maxsize=1024)
    def lineage_plan(self, sql):
        """PURPOSE: Inspect SQLite statement read dependencies without execution.
        INPUT: Saved SELECT/WITH. OUTPUT: Read column set and optional directly parsed single-table bindings.
        """
        if not sql or not QUERY.match(sql):
            return None, None
        reads = set()

        def capture(action, table, column, database, context):
            """PURPOSE: Observe reads during prepare. INPUT: SQLite authorizer fields. OUTPUT: Allow code."""
            if action == sqlite3.SQLITE_READ:
                reads.add((table.casefold(), (column or '').casefold(), database))
            return sqlite3.SQLITE_OK

        self.connection.set_authorizer(capture)
        try:
            sql_id = sha256(sql.encode()).hexdigest()[:24]
            list(self.connection.execute(f'EXPLAIN /* nl2el-v3:{sql_id} */ ' + sql))
        except sqlite3.Error:
            return None, None
        finally:
            self.connection.set_authorizer(None)
        return reads, simple_bindings(sql)

    def lineage(self, sql, source):
        """PURPOSE: Separate proven, contradicted and unresolved projection lineage.
        INPUT: Saved statement and checked locator. OUTPUT: A lineage status independent of event TP.
        """
        if source is None:
            return 'lineage_unverified'
        reads, bindings = self.lineage_plan(sql)
        if reads is None:
            return 'lineage_unverified'
        table, column = source.table.casefold(), source.column.casefold()
        if (table, column, 'main') not in reads:
            return 'lineage_mismatch'
        if bindings is None:
            return 'lineage_unverified'
        parsed_table, alias, fields = bindings
        pk = self.locators.tables[table][1]
        row_key = direct_column(fields.get('source_record_id'), alias)
        clock = direct_column(fields.get('timestamp'), alias)
        if parsed_table == table and len(pk) == 1 and row_key == pk[0].casefold() and clock == column:
            return 'lineage_verified'
        if parsed_table != table or (clock is not None and clock != column) or (
            len(pk) == 1 and row_key is not None and row_key != pk[0].casefold()
        ):
            return 'lineage_mismatch'
        return 'lineage_unverified'
