"""Create model clients for the shared JSON Schema completion contract."""

from contextlib import closing
import os

from openai import OpenAI

from nl2eventlog.common.claude_client import ClaudeChatClient
from nl2eventlog.configuration import SETTINGS


def open_client(model, provider=None):
    """PURPOSE: Open a native Anthropic or OpenAI-compatible structured inference client.
    INPUT: Model ID and optional provider. Local inference uses a loopback-compatible SDK endpoint.
    OUTPUT: Context manager closing the client when the caller finishes.
    """
    provider = provider or ('anthropic' if model.startswith('claude-') else 'openai')
    if provider == 'anthropic':
        return closing(ClaudeChatClient(os.environ['ANTHROPIC_API_KEY'], effort=SETTINGS['anthropic_effort'],
                                              timeout=SETTINGS['provider_timeout_seconds'],
                                              max_requests=SETTINGS['anthropic_native_max_requests']))
    if provider == 'openai':
        return closing(OpenAI(timeout=SETTINGS['provider_timeout_seconds'], max_retries=0))
    if provider == 'local':
        return closing(OpenAI(base_url=os.environ.get('NL2EVENTLOG_LOCAL_BASE_URL', 'http://127.0.0.1:8000/v1'),
                              api_key=(os.environ.get('NL2EVENTLOG_LOCAL_API_KEY') or 'local'), timeout=SETTINGS['provider_timeout_seconds'], max_retries=0))
    raise ValueError(f'Unknown model provider: {provider}')
