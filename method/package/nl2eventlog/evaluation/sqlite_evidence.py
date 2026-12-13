"""SQLite case, locator, output-contract and limited lineage evidence for the evaluator."""

from functools import lru_cache
from hashlib import sha256
import json
import re
import sqlite3
from time import monotonic

from nl2eventlog.evaluation.sqlite_output_lineage import output_origins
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
QUERY_PREFIX = re.compile(r'\s*(?:(?:--[^\n]*\n|/\*(?>.*?\*/))\s*)*(?=(?:SELECT|WITH)\b)', re.I | re.S)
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
        if not sql or not (prefix := QUERY_PREFIX.match(sql)):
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
        return reads, simple_bindings(sql[prefix.end():])

    @lru_cache(maxsize=1024)
    def output_lineage(self, sql):
        """PURPOSE: Prove each physical candidate behind an actual output field.
        INPUT: Original SQL. OUTPUT: Projection origins cross-checked against SQLite's read dependencies.
        """
        reads, _ = self.lineage_plan(sql)
        if reads is None or any(column and database != 'main' for _, column, database in reads):
            return {}
        schema = {table: names for table, (_, _, names) in self.locators.tables.items()}
        return {
            field: frozenset(
                origin if origin is not None and all((part.table, part.name, 'main') in reads
                                                     for part in origin.columns) else None
                for origin in origins
            )
            for field, origins in output_origins(sql, schema).items()
        }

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
