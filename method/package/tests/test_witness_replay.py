"""Keep the evaluator replay hint inside a deterministic SQL boundary."""

import sqlite3

from nl2eventlog.evaluation.witness import replay_sql


SQL = """WITH entity_cases AS (
SELECT json_array('ET:fixture','NS:fixture',json_array(json_array(typeof(ec."id"),ec."id"))) AS case_id FROM "items" ec
), raw_event_rows AS (
SELECT json_array('ET:fixture','NS:fixture',json_array(json_array(typeof(item_id),item_id))) AS case_id, stamp
FROM observations)
SELECT r.case_id,r.stamp FROM raw_event_rows r JOIN entity_cases e USING(case_id) ORDER BY 1,2"""


def test_hint_preserves_multiplicity_and_declines_other_ctes():
    """PURPOSE: Prove equivalent rows for both plans and reject non-contract SQL.
    INPUT: Parsed single-key Case CTE, repeated events and a nondeterministic variant.
    OUTPUT: Same ordered rows for both plans and no rewrite for the altered query.
    """
    hinted, used = replay_sql(SQL)
    assert used
    with sqlite3.connect(':memory:') as db:
        db.executescript("""
            CREATE TABLE items(id INTEGER);
            INSERT INTO items VALUES (1),(1),(2),(NULL);
            CREATE TABLE observations(item_id INTEGER,stamp TEXT);
            INSERT INTO observations VALUES (1,'2026-01-02'),(1,'2026-01-02'),(2,'2026-01-03'),(NULL,'2026-01-04');
        """)
        expected = db.execute(SQL).fetchall()
        assert len(expected) == 6
        assert db.execute(hinted).fetchall() == expected
    for variant in (SQL.replace('ec."id")', 'random())', 1),
                    SQL.replace('FROM "items" ec', 'FROM "items" ec LIMIT 1'),
                    'SELECT case_id FROM arbitrary_table'):
        assert replay_sql(variant) == (variant, False)


def test_direct_replay_executes_original_sql_without_compiler_hint():
    """PURPOSE: Preserve exactly the authored three-column Direct SQL even if it resembles compiler output.
    INPUT: Direct SQL with a native-shaped CTE and one source occurrence. OUTPUT: Original SQL replay receipt.
    """
    from nl2eventlog.evaluation.witness import projection_rows

    sql = SQL.replace('SELECT r.case_id,r.stamp', "SELECT r.case_id, 'Observed' AS activity, r.stamp AS timestamp")
    assert replay_sql(sql)[1]
    with sqlite3.connect(':memory:') as db:
        db.executescript("""
            CREATE TABLE items(id INTEGER);
            INSERT INTO items VALUES (1);
            CREATE TABLE observations(item_id INTEGER,stamp TEXT);
            INSERT INTO observations VALUES (1,'2026-01-02');
        """)
        sql_trace, receipts = [], []
        db.set_trace_callback(sql_trace.append)
        rows = projection_rows(db, sql, receipts, triples=True, strict_triples=True)
        assert len(rows) == 1
        assert receipts[0]['case_cte_materialized'] is False
        assert sql_trace == [sql]
