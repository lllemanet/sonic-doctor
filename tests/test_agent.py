"""The agent loop with a fake model and a fake tool server. No API, no switch."""
import asyncio
import types

from sonic_doctor import agent, llm
from sonic_doctor.llm import Reply, ToolCall


class FakeServer:
    """Stands in for the MCP client: one tool, one fixed result."""
    def __init__(self, *_):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def list_tools(self):
        return types.SimpleNamespace(tools=[])

    async def call_tool(self, name, args):
        return types.SimpleNamespace(structured_content={"ev": "ev:X:y@t"}, content=[], is_error=False)

def fake_model(monkeypatch, *replies: Reply) -> list[list]:
    """complete returns the replies in order. The list returned collects the messages of each call."""
    sent, left = [], list(replies)
    def complete(system, messages, tools, **_):
        sent.append(list(messages))
        return left.pop(0)
    monkeypatch.setattr(agent, "complete", complete)
    monkeypatch.setattr(agent, "Client", FakeServer)
    return sent

def test_thinking_blocks_go_back_unchanged(monkeypatch):
    blocks = [{"type": "thinking", "thinking": "", "signature": "sig"},
              {"type": "tool_use", "id": "t1", "name": "db_get", "input": {}}]
    sent = fake_model(monkeypatch,
                      Reply("", [ToolCall("t1", "db_get", {})], content=blocks),
                      Reply("done"))
    text, seen, _ = asyncio.run(agent.run("why?"))
    assert (text, seen) == ("done", {"ev:X:y@t"})
    assert sent[1][1] == {"role": "assistant", "content": blocks}

def test_the_run_stops_at_the_token_budget(monkeypatch):
    call = ToolCall("t1", "db_get", {})
    half = Reply("", [call], content=[], tokens=agent.MAX_RUN_TOKENS // 2 + 1)   # only two together are too many
    sent = fake_model(monkeypatch, half, half)
    text, _, calls = asyncio.run(agent.run("why?"))
    assert (text, len(sent), len(calls)) == ("token budget reached", 2, 1)

def test_a_reply_counts_every_token_read_and_written(monkeypatch, tmp_path):
    usage = types.SimpleNamespace(input_tokens=1, output_tokens=20,
                                  cache_read_input_tokens=300, cache_creation_input_tokens=4000)
    response = types.SimpleNamespace(usage=usage, content=[], model="m", stop_reason="end_turn")
    client = types.SimpleNamespace(messages=types.SimpleNamespace(create=lambda **_: response))
    monkeypatch.setattr(llm, "_client", client)
    monkeypatch.setattr(llm, "LOG", tmp_path / "tokens.jsonl")
    assert llm.complete("s", [], []).tokens == 4321
