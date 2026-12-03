"""Physical value identity for SQLite carrier columns."""

import math

_STORAGE_TYPES = {str: 'text', int: 'integer', float: 'real', bytes: 'blob',
                  bool: 'integer', type(None): 'null'}


def carrier_key(value):
    """PURPOSE: Distinguish SQLite storage classes while preserving scalar equality within each class.
    INPUT: SQLite scalar or legacy boolean selector. OUTPUT: Hashable storage class and value.
    """
    storage = _STORAGE_TYPES.get(type(value))
    if storage is None or (storage == 'real' and math.isnan(value)):
        raise ValueError(f'Unsupported SQLite carrier value: {value!r}')
    if storage == 'integer':
        value = int(value)
    elif storage == 'real' and value == 0:
        value = 0.0
    return storage, value


def carrier_group(expression):
    """PURPOSE: Group a stored value with its storage class, retaining column collation.
    INPUT: SQL column expression. OUTPUT: SQL GROUP BY operands.
    """
    return f'typeof({expression}), {expression}'


def _carrier_literal(storage, raw):
    """PURPOSE: Emit a SQLite literal without converting its storage class.
    INPUT: Normalized storage class and raw value. OUTPUT: Safe SQL literal or scalar expression.
    """
    if storage == 'text':
        if chr(0) in raw:
            return "CAST(X'" + raw.encode('utf-8').hex() + "' AS TEXT)"
        return "'" + raw.replace("'", "''") + "'"
    if storage == 'blob':
        return "X'" + raw.hex() + "'"
    if storage == 'real' and math.isinf(raw):
        return '-9e999' if raw < 0 else '9e999'
    return 'NULL' if raw is None else repr(raw)


def carrier_equality(expression, value, *, operand=None):
    """PURPOSE: Match exactly one storage class and value with SQLite's column collation.
    INPUT: SQL column expression, SQLite scalar, and optional bound-parameter placeholder.
    OUTPUT: Predicate suitable for filtering, counting or CASE matching.
    """
    storage, raw = carrier_key(value)
    value_sql = operand if operand is not None else _carrier_literal(storage, raw)
    return f"(typeof({expression}) = '{storage}' AND {expression} = {value_sql})"


def carrier_membership(expression, values):
    """PURPOSE: Compile a carrier selection using the same comparison as scalar value mapping.
    INPUT: SQL column expression and nonempty iterable of SQLite scalars.
    OUTPUT: SQL predicate with one IN list per storage class.
    """
    by_storage = {}
    for storage, raw in map(carrier_key, values):
        by_storage.setdefault(storage, []).append(_carrier_literal(storage, raw))
    return '(' + ' OR '.join(
        f"(typeof({expression}) = '{storage}' AND {expression} IN ({', '.join(literals)}))"
        for storage, literals in by_storage.items()) + ')'
