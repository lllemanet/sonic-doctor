import json
import os
import time
from dataclasses import dataclass, field

import anthropic

MODEL = os.getenv("MODEL", "claude-haiku-5-5")   # full ID, never an alias
EFFORT = "medium"   # how much the agent's model thinks; written down, so a run records it
LOG = os.getenv("TOKEN_LOG", "tokens.jsonl")
_client = anthropic.Anthropic(max_retries=5, timeout=300.0)   # a larger model can think for over a minute
# Names ending in -local are served by LM Studio. A slow reply is normal there, and a retry would only start it again.
_local = anthropic.Anthropic(base_url="http://127.0.0.1:1234", api_key="local", max_retries=0, timeout=1800.0)
# Names like author/model are OpenRouter's. It takes the same Messages requests, with its own key.
_openrouter = anthropic.Anthropic(base_url="https://openrouter.ai/api",
                                  auth_token=os.getenv("OPENROUTER_API_KEY") or "no-openrouter-key",   # never None: the SDK would then send the Claude key
                                  max_retries=5, timeout=300.0)
# One provider per model, so that two runs measure the same thing.
PINS = {"qwen/qwen3.6-35b-a3b": "parasail/fp8"}

@dataclass
class ToolCall:
    id: str
    name: str
    args: dict

@dataclass
class Reply:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    cut_off: bool = False   # the reply hit a token limit, so text or tool arguments are incomplete
    content: list = field(default_factory=list)   # every block as received, thinking blocks too
    tokens: int = 0   # everything this call read and wrote
    refused: bool = False   # a safety filter stopped the model

def is_local(model: str) -> bool:
    return model.endswith("-local")

def is_openrouter(model: str) -> bool:
    return "/" in model and not is_local(model)

def complete(system, messages, tools, tag="", model=MODEL, schema=None, cache=False, effort=None) -> Reply:
    extra, output = {}, {}
    client = _client
    if is_local(model):   # caching and effort are Claude API settings: not sent to LM Studio
        client, cache, effort = _local, False, None
    elif is_openrouter(model):
        client, cache = _openrouter, False   # cache marks are a Claude API setting
        extra["extra_body"] = {"provider": {
            "only": [PINS[model]], "allow_fallbacks": False,
            "require_parameters": True,   # never a provider that would drop tools or effort
            "data_collection": "deny"}}
    if cache:   # only for a conversation that continues: a write costs 1.25x and pays off when it is read
        system = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]   # tools + system: shared by all cases
        extra["cache_control"] = {"type": "ephemeral"}   # the end of the conversation: shared by the steps of one case
    if schema:   # the reply text is then JSON that matches the schema
        output["format"] = {"type": "json_schema", "schema": schema}
    if effort:
        output["effort"] = effort
    if output:
        extra["output_config"] = output
    t0 = time.monotonic()
    r = client.messages.create(
        model=model, max_tokens=16000, system=system, messages=messages,
        tools=[{"name": t["name"], "description": t["description"],
                "input_schema": t["schema"]} for t in tools], **extra)
    u = r.usage
    with open(LOG, "a") as f:
        f.write(json.dumps({
            "ts": time.time(), "tag": tag, "model": r.model,
            "in": u.input_tokens, "out": u.output_tokens,
            "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
            "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
            "latency_s": round(time.monotonic() - t0, 3),
            "cost": getattr(u, "cost", None),   # USD as charged; only OpenRouter sends it
            "provider": getattr(r, "provider", None),
            "stop": r.stop_reason}) + "\n")
    return Reply(
        refused=r.stop_reason == "refusal",
        tokens=u.input_tokens + u.output_tokens + (getattr(u, "cache_read_input_tokens", 0) or 0)
               + (getattr(u, "cache_creation_input_tokens", 0) or 0),
        content=r.content,
        text="".join(b.text for b in r.content if b.type == "text"),
        tool_calls=[ToolCall(b.id, b.name, b.input)
                    for b in r.content if b.type == "tool_use"],
        cut_off=r.stop_reason in ("max_tokens", "model_context_window_exceeded"))