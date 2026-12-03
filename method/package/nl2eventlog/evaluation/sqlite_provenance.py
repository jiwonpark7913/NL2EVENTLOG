"""Normalize saved predictions and audit their claimed source against read-only SQLite."""

from zoneinfo import ZoneInfo

from nl2eventlog.common.sql_identifiers import quote_identifier








class SQLiteProvenance:
    """Resolve both output formats using actual PK-backed records and source timestamps."""

    def __init__(self, connection, timezone_name):
        """PURPOSE: Load physical table/key metadata. INPUT: Read-only DB and benchmark zone. OUTPUT: Reusable verifier."""
        self.connection = connection
        self.timezone = ZoneInfo(timezone_name)
        self.tables = {}
        self._values = {}
        for (table,) in connection.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            fields = list(connection.execute(f"PRAGMA table_info({quote_identifier(table)})"))
            keys = tuple(col[1] for col in sorted(fields, key=lambda col: col[5]) if col[5])
            self.tables[table.casefold()] = (table, keys, {col[1].casefold(): col[1] for col in fields})
