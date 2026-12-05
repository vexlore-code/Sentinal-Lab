"""SDK wire-format and gateway routing checks with an in-memory transport only."""

import asyncio
import json

import anthropic
import httpx2
import pytest

from backend.adapters.provider_reasoning import ClaudeReasoning, anthropic_base_url
from backend.core.ports import ReasoningReply
from backend.api.main import create_app
from backend.adapters.rules_reasoning import analysis_output
from fastapi.testclient import TestClient


@pytest.mark.parametrize("configured,expected", [
    (None, "https://api.anthropic.com"),
    ("", "https://api.anthropic.com"),
    ("   ", "https://api.anthropic.com"),
    ("https://api.miraiapi.com", "https://api.miraiapi.com"),
])
def test_sdk_routes_messages_and_keeps_auth_out_of_the_body(monkeypatch, configured, expected):
    placeholder = "offline-test-placeholder"
    monkeypatch.setenv("ANTHROPIC_API_KEY", placeholder)
    if configured is None:
        monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    else:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", configured)
    assert anthropic_base_url() == expected
    original = anthropic.AsyncAnthropic
    requests = []

    def handler(request):
        payload = json.loads(request.content)
        assert str(request.url) == expected + "/v1/messages"
        assert request.headers.get("authorization") == "Bearer " + placeholder
        assert request.headers.get("anthropic-version")
        assert request.headers["content-type"].startswith("application/json")
        assert payload["model"] == "claude-sonnet-5"
        assert payload["max_tokens"] == 123
        assert payload["messages"][0]["role"] == "user" and payload["system"]
        assert placeholder not in request.content.decode()
        requests.append(payload)
        return httpx2.Response(200, json={
            "id": "offline-message", "type": "message", "role": "assistant",
            "model": payload["model"], "content": [{"type": "text", "text": "{}"}],
            "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 2},
        })

    def factory(**kwargs):
        assert kwargs["max_retries"] == 0 and kwargs["timeout"] == 3
        return original(**kwargs, http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)))

    monkeypatch.setattr(anthropic, "AsyncAnthropic", factory)
    reply = asyncio.run(ClaudeReasoning("claude-sonnet-5", 3, 123).generate({"quoted_data": "offline evidence"}, "analysis"))
    assert reply.model == "claude-sonnet-5" and reply.tokens_used == 12
    assert len(requests) == 1


def test_gateway_change_invalidates_only_the_claude_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("REASONING_ADAPTER", "rules")
    client = TestClient(create_app(database_path=tmp_path / "gateway.db"))
    runtime = client.app.state.reasoning

    class Stub:
        calls = 0

        async def generate(self, bundle, task):
            self.calls += 1
            return ReasoningReply(json.dumps(analysis_output(bundle)), "offline-stub", 7)

    provider = Stub()
    runtime.adapters["claude"] = provider
    client.post("/agent/settings", json={"adapter": "claude", "model": "claude-sonnet-5"})
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://api.miraiapi.com")
    first = client.get("/scenarios/A/analysis").json()
    repeated = client.get("/scenarios/A/analysis").json()
    assert repeated["cached"] and first["analysis_id"] == repeated["analysis_id"]
    monkeypatch.delenv("ANTHROPIC_BASE_URL")
    official = client.get("/scenarios/A/analysis").json()
    assert official["status"] == "ai" and first["analysis_id"] != official["analysis_id"]
    assert provider.calls == 2
