"""Run the Direct LLM baseline against public context and its three-column output contract."""

import json
import sqlite3

from nl2eventlog.evaluation.witness import projection_rows

SYSTEM = (
    'Generate one read-only SQLite query that directly extracts the requested event log. '
    'Use the supplied public schema, sample rows and Data Dictionary as evidence. '
    'Return exactly case_id, activity, timestamp in that order. '
    'Use the requested business object and instance granularity for case_id. '
    'Assign each physical occurrence to at most one Case. Preserve the multiset: '
    'return one row per occurrence even when independent occurrences have the same three values. '
    'Use UNION ALL for independent event sources. Use documented business Activity and timestamp meanings. '
    'Encode composite Case identifiers with json_array. '
    'Return unsupported when the requested log cannot be defined from the supplied evidence.'
)
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['status', 'sql', 'reason', 'evidence'],
          'properties': {'status': {'type': 'string', 'enum': ['sql', 'unsupported']},
                         'sql': {'type': ['string', 'null']}, 'reason': {'type': 'string'},
                         'evidence': {'type': 'array', 'items': {'type': 'string'}}}}
COLUMNS = ('case_id', 'activity', 'timestamp')


def run_direct(client, model, connection, request, public_context, *, retries=0):
    """PURPOSE: Run bounded Direct SQL generation and Gold-free execution feedback.
    INPUT: Injected structured model client, read-only SQLite, public request/context, approved retry count.
    OUTPUT: SQL, original projection rows, status and usage without evaluator witness columns.
    """
    messages = [{'role': 'system', 'content': SYSTEM},
                {'role': 'user', 'content': json.dumps({'question': request, 'context': public_context},
                                                     ensure_ascii=False)}]
    receipt = {'source_format': 'direct_triples', 'usage': [], 'status': 'failed', 'rows': []}
    for attempt in range(retries + 1):
        response = client.chat.completions.create(
            model=model, temperature=0, messages=messages, response_format={'type': 'json_schema',
                'json_schema': {'name': 'direct_sql_self_correct', 'strict': True, 'schema': SCHEMA}})
        if response.usage is not None:
            receipt['usage'].append({'input_tokens': response.usage.prompt_tokens,
                                     'output_tokens': response.usage.completion_tokens})
        content = response.choices[0].message.content
        decision = json.loads(content)
        receipt.update(sql=decision['sql'], reason=decision['reason'])
        if decision['status'] == 'unsupported':
            receipt['status'] = 'unsupported'
            return receipt
        try:
            rows = projection_rows(connection, decision['sql'], triples=True, strict_triples=True)
            if any(not isinstance(row['activity'], str) or not row['activity'].strip()
                   or row['case_id'] is None or row['timestamp'] is None for row in rows):
                raise ValueError('Event rows require a nonempty activity, Case and timestamp')
            receipt.update(status='accepted', rows=rows)
            return receipt
        except (sqlite3.Error, ValueError, TypeError) as error:
            receipt['reason'] = str(error)
            if attempt < retries:
                messages.extend(({'role': 'assistant', 'content': content},
                                 {'role': 'user', 'content': 'SQLite output check: ' + str(error)}))
    return receipt
