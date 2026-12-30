"""Which server a model name goes to, with fake clients. No API and no local server."""
import json
import types

import pytest

from sonic_doctor import llm


def fake_client(sent: list, name: str):
    """A client that notes what it was asked for and answers with an empty reply."""
    def create(**request):
        sent.append((name, request))
        usage = types.SimpleNamespace(input_tokens=1, output_tokens=1)
        return types.SimpleNamespace(usage=usage, content=[], model=request["model"], stop_reason="end_turn")
    return types.SimpleNamespace(messages=types.SimpleNamespace(create=create))

@pytest.fixture
def sent(monkeypatch, tmp_path) -> list:
    """Both clients are fakes and the token log is a temporary file. The list collects (server, request)."""
    requests = []
    monkeypatch.setattr(llm, "_client", fake_client(requests, "claude"))
    monkeypatch.setattr(llm, "_local", fake_client(requests, "local"))
    monkeypatch.setattr(llm, "_openrouter", fake_client(requests, "openrouter"))
    monkeypatch.setattr(llm, "LOG", tmp_path / "tokens.jsonl")
    return requests

def test_a_local_name_goes_to_your_pc_without_cache_or_effort(sent):
    llm.complete("s", [], [], model="qwen3.6-35b-local", cache=True, effort="medium")
    [(server, request)] = sent
    assert server == "local"
    assert request["system"] == "s"   # plain text: no cache mark on the system prompt
    assert "cache_control" not in request
    assert "output_config" not in request

def test_a_claude_name_goes_to_the_api_with_cache_and_effort(sent):
    llm.complete("s", [], [], model="claude-haiku-5-5", cache=True, effort="medium")
    [(server, request)] = sent
    assert server == "claude"
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert request["cache_control"] == {"type": "ephemeral"}
    assert request["output_config"] == {"effort": "medium"}

def test_an_author_slash_model_name_goes_to_openrouter_pinned(sent):
    llm.complete("s", [], [], model="qwen/qwen3.6-35b-a3b", cache=True, effort="medium")
    [(server, request)] = sent
    assert server == "openrouter"
    assert "cache_control" not in request
    assert request["extra_body"]["provider"] == {
        "only": ["parasail/fp8"], "allow_fallbacks": False,
        "require_parameters": True, "data_collection": "deny"}

def test_the_charged_cost_and_provider_reach_the_token_log(sent, monkeypatch):
    usage = types.SimpleNamespace(input_tokens=1, output_tokens=1, cost=0.002)
    reply = types.SimpleNamespace(usage=usage, content=[], model="m", stop_reason="end_turn", provider="Parasail")
    monkeypatch.setattr(llm._openrouter.messages, "create", lambda **request: reply)
    llm.complete("s", [], [], model="qwen/qwen3.6-35b-a3b", cache=True, effort="medium")
    row = json.loads(llm.LOG.read_text())
    assert (row["cost"], row["provider"]) == (0.002, "Parasail")

def test_the_openrouter_client_always_has_its_own_credential():
    assert str(llm._openrouter.base_url).rstrip("/") == "https://openrouter.ai/api"
    assert llm._openrouter.auth_token   # None would make the SDK send the Claude key

def test_the_local_client_stays_on_this_pc():
    assert str(llm._local.base_url).rstrip("/") == "http://127.0.0.1:1234"
    assert llm._local.api_key == "local"   # never the real key
    assert llm._local.max_retries == 0
