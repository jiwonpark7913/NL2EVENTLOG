"""Lossless JSON representation for ordered SQLite key values."""

import math


def key_value_sql(column):
    """PURPOSE: Preserve a SQLite scalar when embedding a key in JSON.
    INPUT: A quoted physical column expression. OUTPUT: Read-only SQL for one key component.
    """
    # Move a finite binary64 to [1, 2) using exact power-of-two steps. The
    # resulting signed integer significand and exponent preserve all 53 bits.
    absolute = 'abs(v)'
    steps = [(32, f'{absolute}>=4294967296.0'), (8, f'{absolute}>=256.0'),
             (1, f'{absolute}>=2.0'), (-32, f'{absolute}<1.0/4294967296.0'),
             (-8, f'{absolute}<1.0/256.0'), (-1, f'{absolute}<1.0')]
    value_cases = ' '.join(f'WHEN {check} THEN v{"/" if shift > 0 else "*"}{2**abs(shift)}.0'
                           for shift, check in steps)
    exponent_cases = ' '.join(f'WHEN {check} THEN e+({shift})' for shift, check in steps)
    finite = (f'(WITH RECURSIVE binary(v,e) AS (SELECT {column},0 UNION ALL '
              f'SELECT CASE {value_cases} END,CASE {exponent_cases} END FROM binary '
              f'WHERE {absolute}<1.0 OR {absolute}>=2.0) '
              "SELECT json_object('sqlite_real',json_array(CAST(v*4503599627370496.0 AS INTEGER),e-52)) "
              f'FROM binary WHERE {absolute}>=1.0 AND {absolute}<2.0)')
    return (f"CASE typeof({column}) "
            f"WHEN 'blob' THEN json_object('sqlite_blob',lower(hex({column}))) "
            f"WHEN 'real' THEN json(CASE WHEN {column}=0.0 THEN '0.0' "
            f"WHEN {column}>1.7976931348623157e308 THEN '9e999' "
            f"WHEN {column}<-1.7976931348623157e308 THEN '-9e999' ELSE {finite} END) "
            f"ELSE {column} END")


def decode_key_value(value):
    """PURPOSE: Restore extended JSON key components.
    INPUT: A parsed component from an ordered key. OUTPUT: SQLite scalar or unchanged invalid input.
    """
    if not isinstance(value, dict):
        return value
    try:
        if set(value) == {'sqlite_blob'}:
            return bytes.fromhex(value['sqlite_blob'])
        if set(value) == {'sqlite_real'}:
            mantissa, exponent = value['sqlite_real']
            if (type(mantissa) is int and type(exponent) is int and
                    2**52 <= abs(mantissa) < 2**53 and -1126 <= exponent <= 971):
                restored = math.ldexp(mantissa, exponent)
                if restored and math.ldexp(restored, -exponent) == mantissa:
                    return restored
    except (OverflowError, ValueError, TypeError):
        pass
    return value
