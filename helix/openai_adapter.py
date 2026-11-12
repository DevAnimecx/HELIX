"""OpenAI-compatible JSON agent adapter using only the Python standard library.

Set ``HELIX_API_KEY``, ``HELIX_BASE_URL``, and ``HELIX_MODEL``. Calls may incur
provider charges. External model output and skill content are untrusted;
generated code requires isolation before execution.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from .evolution import Candidate, Task


class OpenAIAdapter:
    """Experimental model-backed adapter for observations and candidates."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int = 60,
        max_requests: int | None = None,
        max_reported_tokens: int | None = None,
        event_path: Path | str | None = None,
    ):
        self.api_key = api_key or os.environ.get('HELIX_API_KEY')
        self.base_url = (
            base_url or os.environ.get('HELIX_BASE_URL', 'https://api.openai.com/v1')
        ).rstrip('/')
        self.model = model or os.environ.get('HELIX_MODEL')
        if timeout < 1:
            raise ValueError('timeout must be positive')
        self.timeout = timeout
        if max_requests is not None and (isinstance(max_requests, bool) or max_requests < 1):
            raise ValueError('max_requests must be positive')
        if max_reported_tokens is not None and (
            isinstance(max_reported_tokens, bool) or max_reported_tokens < 1
        ):
            raise ValueError('max_reported_tokens must be positive')
        self.max_requests = max_requests
        self.max_reported_tokens = max_reported_tokens
        self.requests = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.unreported_usage = 0
        self.event_path = Path(event_path) if event_path else None
        if not self.api_key or not self.model:
            raise ValueError('Set HELIX_API_KEY and HELIX_MODEL')
        if not self.base_url.startswith('https://') and not self.base_url.startswith(
            ('http://127.0.0.1:', 'http://localhost:')
        ):
            raise ValueError('API URL must use HTTPS (except local endpoints)')
