import json
from cryptography.fernet import Fernet
import httpx
import pytest

from app import ai_service, store


def _setup_ai(monkeypatch, provider, model, key='sk-test-secret-key-123456'):
    fernet_key = Fernet.generate_key().decode('ascii')
    monkeypatch.setenv('AI_CREDENTIALS_KEY', fernet_key)
    encrypted = Fernet(fernet_key.encode('ascii')).encrypt(key.encode()).decode('ascii')
    monkeypatch.setattr(store, 'get_ai_config', lambda: {
        'provider': provider,
        'model': model,
        'encrypted_key': encrypted,
        'updated': 1700000000,
    })


def test_modern_openai_model_uses_max_completion_tokens_and_omits_temperature(monkeypatch):
    _setup_ai(monkeypatch, 'OpenAI', 'gpt-6-luna')
    seen = []

    def handler(request):
        payload = json.loads(request.content.decode())
        seen.append(payload)
        return httpx.Response(200, json={'choices': [{'message': {'content': 'OK'}}]})

    orig_client = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: orig_client(transport=httpx.MockTransport(handler), **kwargs))

    result = ai_service.completion('hello', test=True)
    assert result['answer'] == 'OK'
    assert len(seen) == 1
    assert 'max_completion_tokens' in seen[0]
    assert 'max_tokens' not in seen[0]
    assert 'temperature' not in seen[0]


def test_http_400_retries_on_max_tokens_and_temperature_errors(monkeypatch):
    _setup_ai(monkeypatch, 'OpenAI', 'custom-future-model')
    attempts = []

    def handler(request):
        payload = json.loads(request.content.decode())
        attempts.append(payload)
        if 'max_tokens' in payload:
            return httpx.Response(400, json={'error': {'message': "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens'."}})
        if 'temperature' in payload:
            return httpx.Response(400, json={'error': {'message': "Unsupported value: 'temperature' does not support 0.2."}})
        return httpx.Response(200, json={'choices': [{'message': {'content': [{'type': 'text', 'text': 'Recovered OK'}]}}]})

    orig_client = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: orig_client(transport=httpx.MockTransport(handler), **kwargs))

    result = ai_service.completion('test', test=True)
    assert result['answer'] == 'Recovered OK'
    assert len(attempts) == 3
    assert 'max_completion_tokens' in attempts[-1]
    assert 'temperature' not in attempts[-1]


def test_error_detail_is_surfaced_and_redacts_keys(monkeypatch):
    _setup_ai(monkeypatch, 'OpenAI', 'gpt-6-luna')

    def handler(request):
        return httpx.Response(400, json={'error': {'message': 'Invalid model gpt-6-luna for key sk-proj-1234567890abcdef'}})

    orig_client = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: orig_client(transport=httpx.MockTransport(handler), **kwargs))

    with pytest.raises(RuntimeError) as exc_info:
        ai_service.completion('test', test=True)
    msg = str(exc_info.value)
    assert 'HTTP 400' in msg
    assert 'gpt-6-luna' in msg
    assert '[redacted]' in msg
    assert 'sk-proj-1234567890abcdef' not in msg
