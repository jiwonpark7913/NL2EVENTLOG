"""Resolve selected SQLite columns through supported, read-only query shapes."""

from dataclasses import dataclass
from itertools import count
import re


TOKEN = re.compile(
    r"""\s+|--[^\n]*|/\*.*?\*/|'(?:[^']|'')*'|"(?:[^"]|"")*"|`(?:[^`]|``)*`|\[[^\]]*\]"""
    r"""|[^\W\d]\w*|\d+(?:\.\d+)?|[^\s]""", re.S
)
CLAUSES = frozenset(('where', 'group', 'having', 'window', 'order', 'limit', 'offset'))
OPERATORS = frozenset(('union', 'intersect', 'except'))
JOIN_WORDS = frozenset(('join', 'left', 'right', 'inner', 'cross', 'outer', 'full', 'natural'))
RESERVED_ALIAS = CLAUSES | JOIN_WORDS | OPERATORS | {'on', 'using', 'indexed', 'not', ',', ';'}
CLOCK_ARGUMENT = {'replace': 0, 'substr': 0, 'substring': 0, 'datetime': 0,
                  'date': 0, 'time': 0, 'strftime': 1}


@dataclass(frozen=True)
class Column:
    relation: int
    table: str
    name: str


@dataclass(frozen=True)
class Origin:
    columns: tuple[Column, ...]
    packed: bool = False
    transformed: bool = False


@dataclass(frozen=True)
class Group:
    tokens: tuple


UNKNOWN = frozenset({None})


def identifier(token):
    """PURPOSE: Interpret a SQLite identifier. INPUT: A token. OUTPUT: Folded identifier or None."""
    if not isinstance(token, str):
        return None
    if token.startswith('"') and token.endswith('"'):
        return token[1:-1].replace('""', '"').casefold()
    if token.startswith('`') and token.endswith('`'):
        return token[1:-1].replace('``', '`').casefold()
    if token.startswith('[') and token.endswith(']'):
        return token[1:-1].casefold()
    return token.casefold() if re.fullmatch(r'[^\W\d]\w*', token) else None


def tokens_for(sql):
    """PURPOSE: Group nested SQL without treating quoted tokens as syntax.
    INPUT: Saved SQL text. OUTPUT: Top-level tokens and parenthesized groups, or an unsupported-shape error.
    """
    stack = [[]]
    for token in TOKEN.findall(sql):
        if token.isspace() or token.startswith(('--', '/*')):
            continue
        if token == '(':
            if len(stack) == 96:
                raise ValueError('Lineage nesting limit')
            stack.append([])
        elif token == ')':
            if len(stack) == 1:
                raise ValueError('Unbalanced projection')
            group = Group(tuple(stack.pop()))
            stack[-1].append(group)
        else:
            stack[-1].append(token.casefold() if identifier(token) and token[0] not in '"`[' else token)
    if len(stack) != 1:
        raise ValueError('Unbalanced projection')
    return tuple(stack[0][:-1] if stack[0][-1:] == [';'] else stack[0])


def has_row_limit(sql):
    """PURPOSE: Detect row selection that a timestamp probe can change.
    INPUT: Original SQL. OUTPUT: Whether an explicit LIMIT or OFFSET appears at any depth.
    """
    def contains_limit(tokens):
        """PURPOSE: Check nested SQL tokens. INPUT: Grouped tokens. OUTPUT: Whether row selection is present."""
        return any(contains_limit(token.tokens) if isinstance(token, Group) else token in {'limit', 'offset'}
                   for token in tokens)

    try:
        return contains_limit(tokens_for(sql))
    except ValueError:
        return True


def split(tokens, separators):
    """PURPOSE: Split expressions or set operations at the current query depth.
    INPUT: Grouped tokens and separators. OUTPUT: Nonempty token spans in original order.
    """
    start = 0
    for index, token in enumerate(tokens):
        if token in separators:
            yield tokens[start:index]
            start = index + 1
    yield tokens[start:]


class Lineage:
    """Resolve physical origin candidates without evaluating or rewriting the original statement."""

    def __init__(self, schema):
        """PURPOSE: Bind one schema. INPUT: Physical table-to-columns mapping. OUTPUT: Relation-scoped resolver."""
        self.schema = schema
        self.relations = count()

    def source(self, tokens, ctes):
        """PURPOSE: Resolve one table or derived query and its alias.
        INPUT: FROM tokens at a source position. OUTPUT: Alias, columns, and tokens consumed.
        """
        first = tokens[0]
        used = 1
        if isinstance(first, Group):
            alias = None
            columns = self.query(first.tokens, ctes)
        else:
            name = identifier(first)
            if name is None:
                raise ValueError('Unsupported FROM source')
            is_main = tokens[1:2] == ('.',)
            if is_main:
                if name != 'main':
                    raise ValueError('Non-main origin')
                name = identifier(tokens[2])
                used = 3
            alias = name
            if isinstance(tokens[used] if used < len(tokens) else None, Group):
                raise ValueError('Table-valued origin')
            if not is_main and name in ctes:
                old = ctes[name]
                if old is None:
                    raise ValueError('Forward or recursive CTE origin')
                identities = {}
                columns = []
                for col, origins in old:
                    updated = set()
                    for origin in origins:
                        if origin is None:
                            updated.add(None)
                            continue
                        parts = []
                        for part in origin.columns:
                            if part.relation not in identities:
                                identities[part.relation] = next(self.relations)
                            parts.append(Column(identities[part.relation], part.table, part.name))
                        updated.add(Origin(tuple(parts), origin.packed, origin.transformed))
                    columns.append((col, frozenset(updated)))
            else:
                relation = next(self.relations)
                columns = [(col, frozenset({Origin((Column(relation, name, col),))}))
                           for col in self.schema[name]]
        if tokens[used:used+1] == ('as',):
            used += 1
            alias = identifier(tokens[used])
            used += 1
        elif used < len(tokens) and tokens[used] not in RESERVED_ALIAS and identifier(tokens[used]):
            alias = identifier(tokens[used])
            used += 1
        return alias, columns, used

    def sources(self, tokens, ctes):
        """PURPOSE: Enumerate local FROM/JOIN bindings.
        INPUT: FROM slice before WHERE/GROUP/etc. OUTPUT: Aliased relations with projected columns.
        """
        relations = []
        offset = 0
        while offset < len(tokens):
            alias, columns, used = self.source(tokens[offset:], ctes)
            if any(alias == known and alias is not None for known, _ in relations):
                raise ValueError('Duplicate source alias')
            relations.append((alias, columns))
            offset += used
            while offset < len(tokens) and tokens[offset] not in {'join', ','}:
                offset += 1
            offset += 1
        return relations

    def case_expression(self, tokens, sources):
        """PURPOSE: Resolve CASE outputs whose simple branch selectors cannot switch under clock probes.
        INPUT: CASE tokens and visible relations. OUTPUT: Result origins or unresolved.
        """
        parts = list(split(tokens[1:-1], {'when', 'then', 'else'}))
        if len(parts) < 4 or parts[0] or len(parts) % 2 != 0:
            return UNKNOWN
        result = frozenset().union(*(self.expression(arm, sources) for arm in parts[2::2]),
                                   self.expression(parts[-1], sources))
        if None in result:
            return UNKNOWN
        projected = {(col.table, col.name) for origin in result for col in origin.columns}
        for predicate in parts[1:-1:2]:
            comparison = next((index for index, item in enumerate(predicate)
                               if item in {'=', 'in'}), None)
            if comparison is None:
                return UNKNOWN
            switch = self.expression(predicate[:comparison], sources)
            arguments = predicate[comparison+1:]
            if len(arguments) == 1 and isinstance(arguments[0], Group):
                arguments = arguments[0].tokens
            if (None in switch or any((col.table, col.name) in projected
                                      for origin in switch for col in origin.columns)
                    or not arguments or any(
                        not isinstance(token, str) or not (
                            token in {',', '-'} or token.isdigit() or token.startswith("'")
                        ) for token in arguments)):
                return UNKNOWN
        return frozenset(Origin(origin.columns, origin.packed, transformed=True) for origin in result)

    def expression(self, tokens, sources):
        """PURPOSE: Follow plain columns, exact JSON tuple keys, and supported clock expressions.
        INPUT: Expression tokens and visible relations. OUTPUT: Possible origins including unknown paths.
        """
        if len(tokens) == 1 and isinstance(tokens[0], Group):
            return self.expression(tokens[0].tokens, sources)
        if len(tokens) == 1 or (len(tokens) == 3 and tokens[1] == '.'):
            name = identifier(tokens[-1])
            alias = identifier(tokens[0]) if len(tokens) == 3 else None
            if len(tokens) == 3 and alias is None:
                return UNKNOWN
            matches = [origins for key, columns in sources if alias is None or key == alias
                       for col, origins in columns if col == name and name is not None]
            return matches[0] if len(matches) == 1 else UNKNOWN
        if tokens[:1] == ('case',) and tokens[-1:] == ('end',):
            return self.case_expression(tokens, sources)
        if len(tokens) != 2 or not isinstance(tokens[1], Group):
            return UNKNOWN
        function = tokens[0]
        arguments = list(split(tokens[1].tokens, {','}))
        if function == 'json_array' and len(arguments) <= 16:
            parts = [self.expression(arg, sources) for arg in arguments]
            if not parts or any(len(part) != 1 for part in parts):
                return UNKNOWN
            options = [next(iter(part)) for part in parts]
            if any(part is None or part.packed or part.transformed or len(part.columns) != 1
                   for part in options):
                return UNKNOWN
            columns = tuple(part.columns[0] for part in options)
            return (frozenset({Origin(columns, packed=True)})
                    if len({column.relation for column in columns}) == 1 else UNKNOWN)
        if function in CLOCK_ARGUMENT:
            offset = CLOCK_ARGUMENT[function]
            if len(arguments) <= offset or any(
                len(arg) != 1 or not isinstance(arg[0], str) or (
                    not arg[0].startswith("'") and not arg[0].isdigit()
                ) for i, arg in enumerate(arguments) if i != offset
            ):
                return UNKNOWN
            return frozenset(Origin(o.columns, transformed=True) if o is not None and not o.packed else None
                             for o in self.expression(arguments[offset], sources))
        return UNKNOWN

    def projection(self, fields, sources):
        """PURPOSE: Resolve projected aliases and stars in ordinal order.
        INPUT: SELECT fields and FROM bindings. OUTPUT: Named output columns and origins.
        """
        columns = []
        for field in split(fields, {','}):
            if field == ('*',) or len(field) == 3 and field[1:] == ('.', '*'):
                alias = identifier(field[0]) if len(field) == 3 else None
                matched = [cols for name, cols in sources if alias is None or name == alias]
                if len(matched) != 1:
                    raise ValueError('Unproven star shape')
                columns.extend(matched[0])
                continue
            if len(field) > 2 and field[-2] == 'as':
                projection, name = field[:-2], identifier(field[-1])
            elif len(field) == 1 or (len(field) == 3 and field[1] == '.'):
                projection, name = field, identifier(field[-1])
            elif identifier(field[-1]) and field[-1] not in {'end', 'null', 'true', 'false'}:
                projection, name = field[:-1], identifier(field[-1])
            else:
                projection, name = field, None
            columns.append((name, self.expression(projection, sources)))
        return columns

    def query(self, tokens, inherited):
        """PURPOSE: Resolve CTEs, derived SELECTs and set-operation output columns.
        INPUT: One grouped query and its outer CTEs. OUTPUT: Ordinal lineage merged across every branch.
        """
        ctes = dict(inherited)
        if tokens[:1] == ('with',):
            tokens = tokens[1:]
            if tokens[:1] == ('recursive',):
                raise ValueError('Recursive origins remain unverified')
            declarations = []
            while True:
                name = identifier(tokens[0])
                tokens = tokens[1:]
                named = None
                if isinstance(tokens[0], Group):
                    named = [identifier(part[0]) if len(part) == 1 else None
                             for part in split(tokens[0].tokens, {','})]
                    tokens = tokens[1:]
                if tokens[:1] != ('as',):
                    raise ValueError('Unsupported CTE declaration')
                tokens = tokens[1:]
                if tokens[:1] == ('not',):
                    tokens = tokens[1:]
                if tokens[:1] == ('materialized',):
                    tokens = tokens[1:]
                if name is None or not isinstance(tokens[0], Group):
                    raise ValueError('Unsupported CTE projection')
                declarations.append((name, named, tokens[0]))
                tokens = tokens[1:]
                if tokens[:1] != (',',):
                    break
                tokens = tokens[1:]
            ctes.update((name, None) for name, _, _ in declarations)
            for name, named, body in declarations:
                cols = self.query(body.tokens, ctes)
                if named is not None:
                    if len(named) != len(cols) or None in named:
                        raise ValueError('Unsupported named CTE projection')
                    cols = [(label, origins) for label, (_, origins) in zip(named, cols)]
                ctes[name] = cols
        result = None
        for branch in split(tokens, OPERATORS):
            if branch[:1] in {('all',), ('distinct',)}:
                branch = branch[1:]
            if branch[:1] != ('select',):
                raise ValueError('Unsupported query branch')
            branch = branch[1:]
            if branch[:1] in {('all',), ('distinct',)}:
                branch = branch[1:]
            start = next((i for i, token in enumerate(branch) if token == 'from'), len(branch))
            end = next((i for i in range(start + 1, len(branch)) if branch[i] in CLAUSES), len(branch))
            projection = self.projection(branch[:start], self.sources(branch[start+1:end], ctes))
            if result is None:
                result = projection
            elif len(result) != len(projection):
                raise ValueError('Unequal compound projections')
            else:
                result = [(name, previous | joined) for (name, previous), (_, joined) in zip(result, projection)]
        return result


def output_origins(sql, schema):
    """PURPOSE: Return conservative original-output origin evidence.
    INPUT: SQLite-validated SQL and main schema. OUTPUT: Each uniquely named output's possible origins.
    """
    try:
        columns = Lineage(schema).query(tokens_for(sql), {})
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError):
        return {}
    result = {}
    for name, origins in columns:
        if name in result:
            result[name] = UNKNOWN
        elif name is not None:
            result[name] = origins
    return result
