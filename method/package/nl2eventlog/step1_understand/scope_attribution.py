"""Specialize a verified route when the public row grain documents multiple purposes."""

from collections import defaultdict
from contextlib import closing
import re

from nl2eventlog.common.attribution_policy import role_words
from nl2eventlog.common.database_io import connect_readonly, quote_identifier
from nl2eventlog.common.graph_identifiers import content_hash
from nl2eventlog.step1_understand.resolve_activity_meanings import deterministic_meanings
from nl2eventlog.step1_understand.validate_event_attribution_paths import _validate_path


def documented_populations(connection, dictionary, physical_columns):
    """PURPOSE: Recognize typed applicability populations explicitly in a table's business grain.
    INPUT: Read-only SQLite, normalized public DD and qualified physical columns. OUTPUT: Conditions,
    meanings and public citations. A documented purpose code must identify each distinct
    branch in the row description. Ambiguous domains and observed codes without evidence are skipped.
    """
    tables = {row['table']: row for row in dictionary.get('tables', [])}
    candidates = defaultdict(list)
    for column in dictionary.get('columns', []):
        table, name = column['table'], column['column']
        if (table, name) not in physical_columns:
            continue
        description = column.get('definition', '')
        if not re.match(r'\s*(?:the )?(?:business )?(?:reason|purpose) for\b', description, re.I):
            continue
        table_record = tables.get(table, {})
        grain = table_record.get('definition', '').split(';', 1)[0]
        branches = [set(role_words(part)) for part in re.split(r'\bor\b', grain, flags=re.I)]
        if len(branches) < 2:
            continue
        field = quote_identifier(name)
        values = connection.execute(
            f'SELECT typeof({field}), {field} FROM {quote_identifier(table)} GROUP BY 1, 2 LIMIT ?',
            (len(branches) + 1,)).fetchall()
        if len(values) != len(branches):
            continue
        population = {}
        for storage_type, value in values:
            if storage_type not in {'text', 'integer', 'real'}:
                break
            semantic = deterministic_meanings(column, value)
            if semantic['status'] != 'supported':
                break
            label = semantic['code_meaning']
            words = set(role_words(label))
            matched = [i for i, branch in enumerate(branches)
                       if (words & branch) - set().union(*(b for j, b in enumerate(branches) if j != i))]
            if len(matched) != 1 or matched[0] in population:
                break
            scope = {'kind': 'equals', 'column': name, 'value': value, 'origin': 'attribution_applicability'}
            population[matched[0]] = {'condition': scope, 'label': label, 'citations': [
                {'evidence_id': column['id'], 'quote': description},
                {'evidence_id': table_record['id'], 'quote': table_record['definition']},
            ]}
        if len(population) == len(branches):
            candidates[table].append(list(population.values()))
    return {table: options[0] for table, options in candidates.items() if len(options) == 1}


def add_attribution_applicability(graph, bindings, database):
    """PURPOSE: Attach independently verified route variants after physical validation and ED reconciliation.
    INPUT: Projected graph, matching native bindings and source database. OUTPUT: Graph with original
    routes and scoped variants. Only nonempty, functional, disjoint partitions of existing routes qualify.
    """
    bindings = {binding['id']: binding for binding in bindings}
    definitions = {event['id']: event for event in graph['event_definitions']}
    objects = {obj['id']: obj for obj in graph['table_key_records']}
    additions = []
    physical_columns = {(table['name'], column['name']) for table in graph['tables'] for column in table['columns']}
    with closing(connect_readonly(database)) as connection:
        populations = documented_populations(connection, graph['data_dictionary'], physical_columns)
        for path in graph['attribution_paths']:
            variants = populations.get(path['from_table'])
            binding = bindings.get(path['event_definition_id'])
            definition = definitions.get(path['event_definition_id'], {})
            if (not variants or not binding or definition.get('extraction_status') != 'executable'
                    or path['validation_status'] != 'valid' or path.get('role_scope')
                    or path.get('applicability') or not path['joins']):
                continue
            proof = path['case_map']
            target = objects[path['target_table_key_id']]
            keys = proof['source_event_key_columns']
            typed = next((et['kind'] == 'supertype' for et in graph['entity_types'] if et['id'] == path['to']), False)
            scoped = []
            for variant in variants:
                term = variant['condition']
                applicability = {**variant, 'base_path_id': path['id']}
                narrowed = {**binding, 'documented_source_conditions': [
                    *binding.get('documented_source_conditions', []), term]}
                metrics, sql, params = _validate_path(connection, narrowed, keys, target['anchor_table'],
                    target['key_columns'], path['joins'], type_tag=target['anchor_table'] if typed else None,
                    allow_many=False, applicability=applicability)
                if not metrics['passed']:
                    continue
                token = content_hash([path['id'], term])[:16]
                scoped.append({**path, 'id': 'AP:' + token, 'applicability': applicability,
                               'case_map': {**proof, 'id': 'CM:' + token, 'map_sql': sql,
                                            'map_parameters': params, 'validation': metrics},
                               'evidence': [*path.get('evidence', []), {
                                   'kind': 'documented_attribution_applicability', **applicability}]})
            if (len(scoped) >= 2 and sum(p['case_map']['validation']['matched_source_rows'] for p in scoped)
                    == proof['validation']['matched_source_rows']):
                additions.extend(scoped)
    graph['attribution_paths'].extend(sorted(additions, key=lambda item: item['id']))
    return graph
