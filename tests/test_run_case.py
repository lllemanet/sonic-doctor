"""Cost of a run, from a made-up token log. No model and no switch."""
import json

import pytest

from evals import run_case


def row(ts, tag, tokens_in, out, cache_read, cache_write) -> str:
    return json.dumps({"ts": ts, "tag": tag, "in": tokens_in, "out": out,
                       "cache_read": cache_read, "cache_write": cache_write}) + "\n"

def test_usage_prices_each_token_type_of_the_agent_calls(tmp_path, monkeypatch):
    log = tmp_path / "tokens.jsonl"
    log.write_text(row(9, "step0", 7, 7, 7, 7)   # before the run
                   + row(10, "step0", 400_000, 500_000, 1_000_000, 3_000_000)
                   + row(11, "judge", 7, 7, 7, 7)   # not an agent call
                   + row(12, "step1", 600_000, 1_500_000, 2_000_000, 1_000_000)
                   + row(13, "step0", 7, 7, 7, 7))   # after the run
    monkeypatch.setattr(run_case.llm, "LOG", str(log))
    monkeypatch.setattr(run_case.llm, "MODEL", "claude-haiku-5-5")
    result = run_case.usage(10, 12)
    cost = result.pop("cost_usd")
    assert result == {"in": 1_000_000, "out": 2_000_000, "cache_read": 3_000_000,
                      "cache_write": 4_000_000, "calls": 2, "providers": []}
    # USD per million: in 0.10, out 0.50, cache read 0.01, cache write 0.125
    assert cost == pytest.approx(1 * 0.10 + 2 * 0.50 + 3 * 0.01 + 4 * 0.125)
    monkeypatch.setattr(run_case.llm, "MODEL", "a-model-without-a-price")
    assert run_case.usage(10, 12)["cost_usd"] is None   # unknown, not 0

def test_usage_prefers_the_charged_cost(tmp_path, monkeypatch):
    log = tmp_path / "tokens.jsonl"
    charged = {"ts": 10, "tag": "step0", "in": 1, "out": 1, "cache_read": 0, "cache_write": 0,
               "cost": 0.002, "provider": "Parasail"}
    log.write_text(json.dumps(charged) + "\n" + json.dumps(charged) + "\n")
    monkeypatch.setattr(run_case.llm, "LOG", str(log))
    monkeypatch.setattr(run_case.llm, "MODEL", "qwen/qwen3.6-35b-a3b")
    result = run_case.usage(10, 12)
    assert result["cost_usd"] == pytest.approx(0.004)
    assert result["providers"] == ["Parasail"]

def test_a_local_run_records_no_effort(monkeypatch):
    monkeypatch.setattr(run_case.llm, "MODEL", "qwen3.6-35b-local")
    assert run_case.effort() is None
    monkeypatch.setattr(run_case.llm, "MODEL", "claude-haiku-5-5")
    assert run_case.effort() == run_case.llm.EFFORT
