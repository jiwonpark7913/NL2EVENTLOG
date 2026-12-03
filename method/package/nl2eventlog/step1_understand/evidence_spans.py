"""Give semantic roles handles for exact, immutable source spans."""

import re

_BOUNDARY = re.compile(r'(?<=[.!?])\s+|[;\n]\s*')


def evidence_spans(statements):
    """PURPOSE: Create short handles for source clauses without asking the model to copy them.
    INPUT: Ordered mapping of source IDs to exact public text.
    OUTPUT: Handle-to-source-and-text mapping, preserving literal evidence for validation.
    """
    spans = {}
    for source, text in statements.items():
        for clause in _BOUNDARY.split(text):
            if clause.strip():
                spans[f'S{len(spans) + 1}'] = {'evidence_id': source, 'quote': clause.strip()}
    return spans


def resolve_spans(references, spans, allowed):
    """PURPOSE: Restore exact supplied citations for one decision.
    INPUT: References, catalog and allowed handles. OUTPUT: Distinct literal citations or None.
    """
    if not references or any(key not in allowed for key in references):
        return None
    return [spans[key] for key in dict.fromkeys(references)]
