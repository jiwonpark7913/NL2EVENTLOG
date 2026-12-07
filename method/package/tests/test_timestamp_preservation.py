"""Regress lossless clock projection and timezone-aware ordering."""

from contextlib import closing
from fractions import Fraction
import json
from pathlib import Path
import sqlite3

import pytest

from nl2eventlog.common.data_dictionary import normalize_dictionary
from nl2eventlog.common.timestamp_policy import documented_timezone, event_time_order, order_extracted_events
from nl2eventlog.step1_understand.detect_and_normalize_timestamps import detect_timestamps
from nl2eventlog.step1_understand.eeg_configuration import DbuConfig
from nl2eventlog.step1_understand.project_runtime_evidence_graph import _timestamp_candidate
from nl2eventlog.step3_execute.compile_event_log_sql import _timestamp, _timestamp_component_fields
from nl2eventlog.step3_execute.diagnose_output import timestamp_signature
from nl2eventlog.step3_execute.summarize_event_log_behavior import build_process_summary


def projected_clock(db, binding):
    """PURPOSE: Run compiler clock projections on SQLite. INPUT: DB and ES binding. OUTPUT: Export fields per row."""
    components = _timestamp_component_fields(binding, "s")
    fields = ", ".join(f"{sql} AS {name}" for name, sql in components.items())
    db.row_factory = sqlite3.Row
    return [dict(row) for row in db.execute(f"SELECT {_timestamp(binding, 's')} AS timestamp, {fields} FROM events s")]


def test_raw_clock_and_source_zone_preserved():
    """PURPOSE: Preserve naive and offset values verbatim. INPUT: Mixed clocks. OUTPUT: Original TEXT and row zone."""
    values = ["2025-01-01 10:10:10.000000000", "2025-01-01T09:01:02.123456789+09:00", "2025-01-01T01:00:00Z"]
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE events (stamp TEXT)")
        db.executemany("INSERT INTO events VALUES (?)", [(x,) for x in values])
        rows = projected_clock(db, {"kind": "direct", "column": "stamp", "timezone": "America/New_York"})
        assert [r["timestamp"] for r in rows] == values
        assert [r["timestamp_raw_value"] for r in rows] == values
        assert [r["timestamp_timezone"] for r in rows] == ["America/New_York", "+09:00", "Z"]
        old = projected_clock(db, {"kind": "direct", "column": "stamp", "timezone": "UTC",
                                   "native_timezone": "assumed_utc"})
        assert old[0]["timestamp_timezone"] is None


def test_preserve_epoch_json_number_and_split_clock_components():
    """PURPOSE: Keep integer nanoseconds and JSON numeric precision. INPUT: Physical records. OUTPUT: Raw exports."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE events (epoch INTEGER, payload TEXT, day TEXT, clock TEXT)")
        token = "1735689600000000000.12345678"
        db.execute("INSERT INTO events VALUES (?,?,?,?)",
                   (1735689600000000001, '{"clock":'+token+'}', "20250101", "01:02:03.123456789+09:00"))
        epoch = projected_clock(db, {"kind": "direct", "column": "epoch", "detected_format": "epoch_ns"})[0]
        assert epoch["timestamp"] == 1735689600000000001
        assert epoch["timestamp_timezone"] is None
        assert event_time_order(epoch)[0] == 0
        payload = projected_clock(db, {"kind":"json_path", "column":"payload", "json_path":"$.clock",
                                       "detected_format":"epoch_ns"})[0]
        assert payload["timestamp"] == payload["timestamp_raw_value"] == token
        assert event_time_order(payload) < event_time_order(epoch)
        split = projected_clock(db, {"kind":"date_clock", "date_column":"day", "clock_column":"clock"})[0]
        assert split["timestamp"] == '["20250101","01:02:03.123456789+09:00"]'
        assert split["timestamp_day"] == "20250101"
        assert split["timestamp_clock"] == "01:02:03.123456789+09:00"
        assert split["timestamp_timezone"] == "+09:00"
        assert event_time_order(split)[0] == 0


def test_absolute_order_keeps_nanoseconds_and_does_not_conflate_clock_domains():
    """PURPOSE: Order comparable instants. INPUT: Named, offset, ambiguous and naive clocks. OUTPUT: True DFG order."""
    events = [
        {"activity":"later", "timestamp":"2025-01-01T01:00:00.000000002Z"},
        {"activity":"earlier", "timestamp":"2025-01-01T10:00:00.000000001+09:00"},
        {"activity":"first", "timestamp":"2024-12-31 19:00:00", "timestamp_timezone":"America/New_York"},
    ]
    assert [r["activity"] for r in sorted(events, key=event_time_order)] == ["first", "earlier", "later"]
    report = build_process_summary([dict(r, case_id="A") for r in events], query_id="test")
    assert [r["activities"] for r in report["trace_variants_top_n"]] == [["first", "earlier", "later"]]
    report = build_process_summary([dict(events[0], case_id="A"),
                                    {"case_id":"A", "timestamp":"2025-01-01 00:00:00", "activity":"local"}],
                                   query_id="test")
    assert not report["dfg_edges"] and report["incomparable_clock_case_count"] == 1
    assert event_time_order({"timestamp":"2025-11-02 01:30:00", "timestamp_timezone":"America/New_York"})[0] == 2


def test_timezone_flows_from_dictionary_to_event_binding(tmp_path):
    """PURPOSE: Verify scoped DD into compiled clocks. INPUT: Three declared zones. OUTPUT: Column, table and DB precedence."""
    db_path = tmp_path / "test.sqlite"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, arrived_at TEXT, ended_at TEXT)")
        db.execute("CREATE TABLE approvals (id INTEGER PRIMARY KEY, approved_at TEXT)")
        db.execute("INSERT INTO events VALUES (1,'2025-01-01 01:00:00','2025-01-01 02:00:00')")
        db.execute("INSERT INTO approvals VALUES (1,'2025-01-01 02:00:00')")
    raw = {"timezone":"UTC", "tables":[{"name":"events","time_zone":"Europe/Paris", "columns":[
        {"name":"arrived_at","timezone":"Asia/Tokyo","description":"Actual arrival timestamp."},
        {"name":"ended_at","description":"Actual end timestamp."}]},
        {"name":"approvals","columns":[{"name":"approved_at","description":"Actual approval timestamp."}]}]}
    from nl2eventlog.common.database_io import load_inputs
    dd_path = Path(tmp_path) / "dictionary.json"
    dd_path.write_text(json.dumps(raw))
    tables, dd, _ = load_inputs(db_path, dd_path)
    from nl2eventlog.step1_understand.profile_table_values import profile_tables
    profiles = profile_tables(db_path, tables, 5)
    units, _ = detect_timestamps(db_path, tables, profiles, dd, DbuConfig())
    assert {(u["table"],u["columns"][0]): _timestamp_candidate(u)["timezone"] for u in units} == {
        ("events","arrived_at"):"Asia/Tokyo", ("events","ended_at"):"Europe/Paris", ("approvals","approved_at"):"UTC"}
    assert normalize_dictionary({"timezone":"unknown"})["timezone"] is None


@pytest.mark.parametrize("metadata", [
    {"timezone": "Time is recorded in UTC." * 30},
    {"description": "Time zone: UTC", "definition": "Timestamps are in Europe/Paris."},
    {"time_zone": "UTC+09:60"},
    {"timezone": {"unvalidated": "UTC"}},
    {"timezone": "Europe/Paris", "time_zone": "Asia/Tokyo"},
])
def test_non_executable_timezone_metadata_is_ignored(metadata):
    """PURPOSE: Reject prose, malformed and conflicting zones. INPUT: Public DD fields. OUTPUT: Unknown timezone."""
    assert documented_timezone(metadata) is None


@pytest.mark.parametrize("zone", ["Invalid zone.", "America/New_York"])
def test_raw_order_does_not_parse_homogeneous_clocks(monkeypatch, zone):
    """PURPOSE: Skip per-event normalization in extraction and diagnostics.
    INPUT: Homogeneous fixed-width values and optional local timezone. OUTPUT: Preserved order and wall-time limit.
    """
    from nl2eventlog.common import timestamp_policy
    from unittest.mock import Mock
    parse = Mock(side_effect=AssertionError("raw order must not build an instant"))
    monkeypatch.setattr(timestamp_policy, "iso_clock", parse)
    stamps = ["2025-03-01 01:00:00.123456780", "2025-03-01 01:00:00.123456789"]
    rows = [dict(case_id="C", event_id=str(i), activity=str(i), timestamp=stamp, timestamp_timezone=zone)
            for i, stamp in enumerate(stamps)]
    ordered, diagnostics = order_extracted_events(rows)
    assert ordered == rows
    assert diagnostics == {"source_value_cases": 1, "comparison_key_cases": 0,
                           "wall_clock_only_cases": 1, "incomparable_cases": 0}
    summary = build_process_summary(rows[::-1], query_id="test")
    assert summary["trace_variants_top_n"] == [{"activities": ["0", "1"], "count": 1}]
    assert summary["wall_clock_only_case_count"] == 1
    parse.assert_not_called()


def test_mixed_absolute_order_uses_comparison_keys_and_marks_unknown_cases():
    """PURPOSE: Compare mixed clocks using only valid metadata.
    INPUT: Inline offsets, epochs, unknown local time and a DST fold. OUTPUT: Preserved raw timestamps and order limits.
    """
    rows = [
        {"case_id": "C1", "event_id": "Z", "timestamp": "2025-12-31T23:00:00Z"},
        {"case_id": "C1", "event_id": "offset", "timestamp": "2026-01-01T00:30:00+02:00"},
        {"case_id": "C2", "event_id": "s", "timestamp": 3, "timestamp_clock_encoding": "epoch_s"},
        {"case_id": "C2", "event_id": "ms", "timestamp": 2000, "timestamp_clock_encoding": "epoch_ms"},
        {"case_id": "C3", "event_id": "local", "timestamp": "2025-12-31 22:00:00", "timestamp_timezone": "Invalid zone."},
        {"case_id": "C3", "event_id": "aware", "timestamp": "2025-12-31T23:00:00Z"},
        {"case_id": "C4", "event_id": "DST", "timestamp": "2025-11-02 01:30:00", "timestamp_timezone": "America/New_York"},
        {"case_id": "C4", "event_id": "UTC", "timestamp": "2025-11-02T05:30:00Z"},
    ]
    ordered, diagnostics = order_extracted_events(rows)
    assert ordered == [rows[i] for i in (1, 0, 3, 2, 4, 5, 6, 7)]
    assert [row["event_id"] for row in ordered] == ["offset", "Z", "ms", "s", "local", "aware", "DST", "UTC"]
    assert diagnostics == {"source_value_cases": 0, "comparison_key_cases": 4,
                           "wall_clock_only_cases": 0, "incomparable_cases": 2}


def test_invalid_inline_offset_has_no_instant():
    """PURPOSE: Avoid interpreting malformed source offsets. INPUT: Invalid minutes. OUTPUT: Incomparable clock."""
    assert event_time_order({"timestamp": "2025-03-01T01:00:00+00:99"})[0] == 2


def test_unknown_format_survives_the_public_extraction_path(tmp_path):
    """PURPOSE: Prove a documented occurrence survives discovery, PI binding and publication.
    INPUT: Public synthetic transfers, two source clock formats and an invalid timezone hint.
    OUTPUT: Original values, preserved clock source and an explicit chronology limit.
    """
    from examples.run import EXPLICIT, FIXTURE, ExampleClient, ExampleEncoder, make_database
    from nl2eventlog.runtime import HAIKU, prepare_eeg, run

    database = tmp_path / 'source.sqlite'
    dictionary = tmp_path / 'dictionary.json'
    make_database(database)
    raw = json.loads((FIXTURE / 'dictionary.json').read_text())
    raw['timezone'] = 'This describes the storage policy, rather than naming an executable timezone.'
    dictionary.write_text(json.dumps(raw))
    unrecognized = '1 mars 2025 09:00:00.123456789'
    offset_seconds = '2025-03-02T09:00:30.123456789+01:00:30'
    with closing(sqlite3.connect(database)) as db, db:
        db.executemany('UPDATE transfers SET dispatched_at=? WHERE id=?',
                       [(unrecognized, 1), (offset_seconds, 2)])

    eeg = prepare_eeg(database, dictionary, build_client=ExampleClient(), cache=tmp_path / 'cache')
    dispatch = next(ed for ed in eeg.graph['event_definitions']
                    if ed['timestamp_columns'] == ['dispatched_at'])
    clock, = dispatch['timestamp_candidates']
    assert clock['parse_ratio'] == 0.5
    assert clock['timezone'] is None
    assert dispatch['validation_axes']['physical_validity'] == 'valid'
    result = run(database, EXPLICIT, eeg=eeg, client=ExampleClient(),
                 model=HAIKU, encoder=ExampleEncoder())['outcome']
    assert result['status'] == 'accepted'
    assert {row['timestamp'] for row in result['rows'] if row['timestamp_raw_column'] == 'dispatched_at'} == {
        unrecognized, offset_seconds,
    }
    assert result['execution_review']['report']['execution']['diagnostics']['timestamp_order']['incomparable_cases'] == 2


def test_split_clock_retains_source_types_and_fractional_order():
    """PURPOSE: Keep original split components and compare documented fractional elapsed seconds.
    INPUT: INTEGER calendar day, REAL seconds within the day and a structured zone.
    OUTPUT: Exact fractional key and unchanged typed components in the log.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('CREATE TABLE events (day INTEGER, seconds REAL)')
        db.execute('INSERT INTO events VALUES (20260101, 1.25)')
        row, = projected_clock(db, {'kind': 'compact_date_seconds', 'date_column': 'day',
                                   'seconds_column': 'seconds', 'timezone': 'UTC'})
    assert row['timestamp'] == '[20260101,1.25]'
    assert type(row['timestamp_day']) is int and row['timestamp_day'] == 20260101
    assert type(row['timestamp_clock']) is float and row['timestamp_clock'] == 1.25
    earlier = event_time_order({'timestamp': '2026-01-01T00:00:01.000Z'})
    later = event_time_order(row)
    assert later[:2] == earlier[:2] == (0, '')
    assert later[2] - earlier[2] == Fraction(1, 4)


def test_optional_clock_metadata_does_not_change_source_identity():
    """PURPOSE: Recognize real clock changes independently of optional metadata.
    INPUT: A source binding, documentary changes and different columns or units. OUTPUT: Physical equality only.
    """
    base = {'kind': 'direct', 'column': 'created_at', 'format': 'iso_offset'}
    assert timestamp_signature(base) == timestamp_signature({
        **base, 'timezone': 'UTC', 'format': 'iso_datetime', 'offset_minutes': 0,
    })
    assert timestamp_signature(base) != timestamp_signature({**base, 'column': 'updated_at'})
    assert timestamp_signature({**base, 'kind': 'epoch_seconds'}) != timestamp_signature({
        **base, 'kind': 'epoch_ms',
    })


def test_source_clock_orders_fractional_offsets_without_changing_legacy_scoring():
    """PURPOSE: Preserve exact Method order while keeping the evaluator's existing time-key contract.
    INPUT: Equivalent nanosecond instants with Z and a fractional-second offset.
    OUTPUT: Equal Method comparison keys and the unchanged legacy clock value.
    """
    from nl2eventlog.common.timestamp_policy import timestamp_order

    utc = '2026-01-01T00:00:00.000000001Z'
    offset = '2026-01-01T01:00:00.500000001+01:00:00.5'
    assert event_time_order({'timestamp': utc}) == event_time_order({'timestamp': offset})
    assert timestamp_order(offset)[2] == timestamp_order(utc)[2] - Fraction(1, 2)


def test_relation_evidence_reads_source_clocks_and_preserves_precision():
    """PURPOSE: Keep optional temporal relationship evidence independent of SQL date conversion.
    INPUT: Linked child/parent intervals with a nanosecond boundary and an optional local-only clock.
    OUTPUT: Exact overlap classification or unavailable evidence for mixed time axes.
    """
    from nl2eventlog.step1_understand.assess_table_reference_evidence import profile_temporal_evidence

    reference = {'child_table': 'child', 'parent_table': 'parent', 'columns': [('parent_id', 'id')]}
    keys = [{'table': table, 'pk': ['id']} for table in ('child', 'parent')]
    clocks = [{'table': table, 'ts_id': f'{table}.{column}', 'source': 'column', 'columns': [column]}
              for table in ('child', 'parent') for column in ('started_at', 'finished_at')]
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE parent (id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT);
            CREATE TABLE child (id INTEGER PRIMARY KEY, parent_id INTEGER, started_at TEXT, finished_at TEXT);
            INSERT INTO parent VALUES (1, '2026-01-01T01:00:30.000000002+01:00:30', '2026-01-01T00:00:01Z');
            INSERT INTO child VALUES (1, 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00.000000001Z');
        """)
        options = {'containment_threshold': 1, 'precedes_threshold': 1, 'tolerance_seconds': 0}
        comparable = profile_temporal_evidence(db, reference, keys, clocks, {}, **options)
        db.execute("UPDATE child SET started_at='2026-01-01 00:00:00'")
        incomparable = profile_temporal_evidence(db, reference, keys, clocks, {}, **options)
    assert comparable['clock_basis'] == 'absolute'
    assert comparable['temporal_relation'] == 'temporal_precedes'
    assert comparable['interval_containment_ratio'] == 0
    assert incomparable['status'] == 'unavailable'


def test_calendar_day_does_not_supply_a_midnight_instant():
    """PURPOSE: Preserve day granularity when comparing unlike clock representations.
    INPUT: A calendar date and a timezone-aware occurrence on the same case.
    OUTPUT: Original source order with an incomparable chronology receipt.
    """
    rows = [
        {'case_id': 'A', 'event_id': 'day', 'timestamp': '2025-03-01', 'timestamp_timezone': 'UTC'},
        {'case_id': 'A', 'event_id': 'clock', 'timestamp': '2025-03-01T08:00:00Z'},
    ]
    ordered, diagnostics = order_extracted_events(rows)
    assert ordered == rows
    assert diagnostics['incomparable_cases'] == 1
    assert order_extracted_events(rows[:1])[1]['source_value_cases'] == 1
