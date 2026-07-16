import json

import pytest

from cmdsmith.client import ProviderClient, ProviderError
from cmdsmith.config import Settings


def settings(tmp_path, base_url, **overrides):
    values = dict(
        profile="test",
        model="future-model-no-registry-entry",
        base_url=base_url,
        api_style="responses",
        api_key_env="TEST_KEY",
        api_key="token",
        timeout=2,
        retries=0,
        max_output_tokens=123,
        reasoning_effort="none",
        verbosity="low",
        path=tmp_path / "config.toml",
    )
    values.update(overrides)
    return Settings(**values)


def test_responses_request_and_result(provider_server, tmp_path):
    server, base_url = provider_server
    server.document = {
        "output": [
            {
                "type": "message",
                "content": [{"type": "output_text", "text": "tree -I __pycache__"}],
            }
        ]
    }
    result = ProviderClient(settings(tmp_path, base_url)).complete("hide pycache")
    assert result.text == "tree -I __pycache__"
    method, path, headers, body = server.requests.pop()
    assert (method, path) == ("POST", "/v1/responses")
    assert headers["Authorization"] == "Bearer token"
    assert body["model"] == "future-model-no-registry-entry"
    assert body["store"] is False
    assert body["stream"] is False
    assert body["reasoning"] == {"effort": "none"}
    assert "Target" in body["instructions"]


def test_chat_profile(provider_server, tmp_path):
    server, base_url = provider_server
    server.document = {"choices": [{"message": {"content": "pwd"}}]}
    client = ProviderClient(
        settings(tmp_path, base_url, api_style="chat", api_key=None)
    )
    assert client.complete("where am I").text == "pwd"
    _, path, headers, body = server.requests.pop()
    assert path == "/v1/chat/completions"
    assert "Authorization" not in headers
    assert body["temperature"] == 0


def test_responses_stream(provider_server, tmp_path):
    server, base_url = provider_server
    events = [
        {"type": "response.created"},
        {"type": "response.output_text.delta", "delta": "hello "},
        {"type": "response.output_text.delta", "delta": "world"},
        {"type": "response.completed"},
    ]
    server.content_type = "text/event-stream"
    server.raw_body = "".join(
        f"data: {json.dumps(event)}\n\n" for event in events
    ).encode()
    assert (
        "".join(ProviderClient(settings(tmp_path, base_url)).stream("hi"))
        == "hello world"
    )


def test_model_discovery_is_live(provider_server, tmp_path):
    server, base_url = provider_server
    server.document = {"data": [{"id": "z-model"}, {"id": "a-model"}]}
    assert ProviderClient(settings(tmp_path, base_url)).models() == [
        "a-model",
        "z-model",
    ]
    assert server.requests.pop()[1] == "/v1/models"


def test_provider_error_is_concise(provider_server, tmp_path):
    server, base_url = provider_server
    server.status = 400
    server.document = {"error": {"message": "model is unavailable"}}
    with pytest.raises(ProviderError, match="HTTP 400: model is unavailable"):
        ProviderClient(settings(tmp_path, base_url)).complete("hello")
