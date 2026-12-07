"""Versioned, independently validated Step 2 model roles."""

from __future__ import annotations
import hashlib
import json
import os
from nl2eventlog.common.prompt_loader import load_prompt
from nl2eventlog.configuration import INTERPRETATION
import time
from jsonschema import Draft202012Validator
from nl2eventlog.common.runtime_input_contract import POLICY_VERSION, require_no_oracle_payload
from nl2eventlog.step2_retrieve_and_interpret.serialize_role_payloads import prepare_payload, reject_output_pool_ids, VERSION as WIRE_VERSION
VERSION = 'step2-independent-eeg-crosscheck-v5'
EXAMPLE_VERSION = 'step2-illustrative-v1'
ROLES = ('minimal_intent', 'case_choice', 'event_choices')
PROMPT_FILES = {role: role for role in ROLES}
from nl2eventlog.common.llm_usage import chat_settings
from nl2eventlog.common.json_schema import record


def array(items):
    """PURPOSE: Define an array schema. INPUT: Item schema. OUTPUT: Array schema."""
    return {'type': 'array', 'items': items}


def choice(values):
    """PURPOSE: Restrict enum values. INPUT: Allowed strings. OUTPUT: String schema."""
    return {'type': 'string', 'enum': list(values)}


TEXT = {'type': 'string'}
IDS = array(TEXT)
ACTIVITY_SCOPE = choice(['explicit', 'implicit'])
SCHEMAS = {
    'minimal_intent': record(objective=TEXT, case_intent=TEXT, activity_intent=TEXT, activity_mode=ACTIVITY_SCOPE),
    'case_choice': record(choice=TEXT),
    'event_choices': record(choices=IDS),
}

CONTEXT_LIMITS = INTERPRETATION['role_context_prechecks']


class Step2ContextLimitExceeded(RuntimeError):
    """A request too large for the model's context window; never sent and not a semantic-selection failure."""


class PIRequestBudget:
    """Bound the model calls used to interpret the request and select EEG knowledge."""

    def __init__(self, max_calls, max_input_tokens):
        """PURPOSE: Initialize per-request limits. INPUT: Positive call and estimated input budgets.
        OUTPUT: Independent accounting state for a single request.
        """
        if min(max_calls, max_input_tokens) < 1:
            raise ValueError('invalid_pi_request_budget')
        self.max_calls = max_calls
        self.max_input_tokens = max_input_tokens
        self.max_lookups = min(12, max_calls)
        self.lookups = 0
        self.calls = 0
        self.estimated_input_tokens = 0
        self.exhausted = None

    def reserve(self, tokens):
        """PURPOSE: Reserve an SDK call before transmission. INPUT: Estimated wire input tokens.
        OUTPUT: None, or a typed unresolved diagnostic before any provider invocation.
        """
        if tokens is None:
            self.exhausted = 'pi_token_estimator_unavailable'
        elif self.calls >= self.max_calls:
            self.exhausted = 'pi_call_budget_exhausted'
        elif self.estimated_input_tokens + tokens > self.max_input_tokens:
            self.exhausted = 'pi_input_token_budget_exhausted'
        if self.exhausted:
            raise ValueError(self.exhausted)
        self.calls += 1
        self.estimated_input_tokens += tokens

    def reserve_lookup(self):
        """PURPOSE: Charge one additional PI lookup under this request's limits.
        INPUT: None. OUTPUT: None, or a diagnostic when another lookup is unavailable.
        """
        if not self.exhausted and self.lookups >= self.max_lookups:
            self.exhausted = 'pi_lookup_budget_exhausted'
        if self.exhausted:
            raise ValueError(self.exhausted)
        self.lookups += 1

    def allow_lookup(self):
        """PURPOSE: Guard optional lookups while retaining the terminal diagnostic.
        INPUT: None. OUTPUT: True after reserving one lookup, false on exhaustion.
        """
        try:
            self.reserve_lookup()
        except ValueError:
            return False
        return True


def _input_tokens(model, messages, schema):
    """PURPOSE: Count request input tokens (messages + structured-output schema) before sending.
    INPUT: Model, chat messages and schema. OUTPUT: Token count, or None without a tokenizer for the model.
    shortcut: o200k_base text count; the provider adds a few framing tokens per message.
    """
    try:
        import tiktoken
        encoding = tiktoken.get_encoding('o200k_base')
    except Exception:
        return None
    text = ''.join(m['content'] for m in messages) + json.dumps(schema)
    return len(encoding.encode(text)) + 4 * len(messages)


def call_role(role, payload, client, model, cache=None, *, few_shot=True, audit_sink=None, payload_encoding=None,
              schema=None, defer_cache_write=False, system_appendix='', binding=None):
    """PURPOSE: Call one isolated role with versioned prompts and validate even cached responses.
    INPUT: Public runtime payload, SDK client, model/cache, example toggle and an optional request-specific
           output schema replacing the role's generic one. With deferred writes, the caller publishes
           only after its additional role-specific checks pass.
    OUTPUT: Parsed response and call telemetry; optional sink retains failures too.
    """
    prompt = load_prompt('step2_retrieve_and_interpret', PROMPT_FILES[role])
    require_no_oracle_payload(payload)
    instructions, examples = prompt.split('\n<!-- examples -->\n', 1)
    system = instructions + (examples if few_shot else '')
    if system_appendix:
        system += '\n' + system_appendix
    schema = schema if schema is not None else SCHEMAS[role]
    transport = prepare_payload(payload, payload_encoding or os.environ.get('NL2EL_STEP2_PAYLOAD_ENCODING', 'compact'))
    system += transport['system_suffix']
    serialized = transport['serialized']
    identity = [POLICY_VERSION, VERSION, EXAMPLE_VERSION, model, system,
                schema, payload, WIRE_VERSION, transport['requested_encoding'], serialized]
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    key = VERSION + ':' + digest
    audit = {'role': role, 'model': model,
             'prompt_version': VERSION + ':' + role,
             'example_set_version': EXAMPLE_VERSION if few_shot else 'disabled',
             'cache_key': key, 'cache_hit': cache is not None and key in cache,
             'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0,
             'elapsed_seconds': 0.0, 'payload_bytes': len(serialized.encode()),
             'payload_transport': {k: v for k, v in transport.items() if k not in {'serialized', 'wire', 'system_suffix'}},
             'cached_input_tokens': None}
    audit['prompt'] = {'system':system,'user':'<runtime_data>\n'+serialized+'\n</runtime_data>','schema':schema}
    adapter = getattr(getattr(client, 'client', None), 'record_binding', None)
    if adapter is not None:
        audit['binding'] = binding
    started = time.perf_counter()
    if audit_sink is not None:
        audit_sink.append(audit)
    try:
        if audit['cache_hit']:
            value = json.loads(json.dumps(cache[key]))
        else:
            messages = [{'role': 'system', 'content': system}, {'role': 'user',
                         'content': '<runtime_data>\n' + serialized + '\n</runtime_data>'}]
            limit = CONTEXT_LIMITS.get(model)
            budget = getattr(client, 'pi_request_budget', None)
            estimate = _input_tokens(model, messages, schema) if limit or budget else None
            audit['context_precheck'] = ({'limit': limit, 'estimated_input_tokens': estimate}
                                         if limit and estimate is not None else 'not_configured')
            if limit and estimate is not None and estimate > limit:
                audit['status_detail'] = 'context_limit_exceeded_not_sent'
                raise Step2ContextLimitExceeded(f'{role}: {estimate} input tokens > {model} limit {limit}')
            if budget:
                budget.reserve(estimate)
            if adapter is not None:
                adapter(binding)
            response = client.chat.completions.create(
                model=model, **chat_settings(model), max_completion_tokens=INTERPRETATION['max_completion_tokens_per_role'],
                response_format={'type': 'json_schema', 'json_schema': {
                    'name': role, 'strict': True, 'schema': schema}},
                messages=messages)
            usage = getattr(response, 'usage', None)
            audit.update(input_tokens=getattr(usage, 'prompt_tokens', 0),
                         output_tokens=getattr(usage, 'completion_tokens', 0),
                         total_tokens=getattr(usage, 'total_tokens', 0))
            details = getattr(usage, 'prompt_tokens_details', None)
            audit['cached_input_tokens'] = (details.get('cached_tokens') if isinstance(details, dict)
                else getattr(details, 'cached_tokens', None))
            message = response.choices[0].message
            audit['raw_response'] = message.content
            if getattr(message, 'refusal', None):
                raise ValueError('Step 2 role refused: ' + role)
            content = message.content
            value = json.loads(content)
        audit['parsed_response'] = value
        errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: str(e.path))
        require_no_oracle_payload(value)
        reject_output_pool_ids(value)
        if errors:
            raise ValueError('Invalid ' + role + ' response: ' + errors[0].message)
        if cache is not None and not defer_cache_write:
            cache[key] = json.loads(json.dumps(value))
        audit['status'] = 'valid_response'
        return value, audit
    except Exception as exc:
        audit.update(status='failed', error_type=type(exc).__name__, rejection=str(exc))
        raise
    finally:
        audit['elapsed_seconds'] = time.perf_counter() - started
