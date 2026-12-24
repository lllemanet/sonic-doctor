import json

from evals import judge
from evals.score import code_points, satisfies, score, write_summary
from sonic_doctor.mcp_server import LINE

T = "@2026-01-01T00:00:00.000000Z"
FOUND = {o["ev"]: o for o in [
    {"ev": "ev:CONFIG_DB:PORT|Ethernet8" + T, "exists": True},
    {"ev": "ev:CONFIG_DB:VLAN_MEMBER|Vlan100|Ethernet12" + T, "exists": False},
    {"ev": "ev:APPL_DB:KEYS_NEIGH_TABLE:Ethernet8*" + T, "keys": [], "more": 0},
    {"ev": "ev:APPL_DB:KEYS_ROUTE_TABLE:*" + T, "keys": [], "more": 3},
]}
CITED = list(FOUND)
CASE = {"expected": {"reference": "Ethernet8 is shut down.", "stage": "config", "must_cite": []}}

def record(root_cause):
    answer = {"root_cause": root_cause, "stage": "config", "evidence": []}
    return {"calls": [], "check": {"answer": answer, "fabricated": []}}

def test_exact_entry_ignores_the_time():
    assert satisfies("ev:CONFIG_DB:PORT|Ethernet8", CITED, FOUND)

def test_invented_id_proves_nothing():
    assert not satisfies("ev:CONFIG_DB:PORT|Ethernet8", ["ev:CONFIG_DB:PORT|Ethernet8@x"], FOUND)

def test_absent_by_direct_read_and_by_complete_listing():
    assert satisfies("absent:CONFIG_DB:VLAN_MEMBER|Vlan100|Ethernet12", CITED, FOUND)
    assert satisfies("absent:APPL_DB:NEIGH_TABLE:Ethernet8:10.10.8.0", CITED, FOUND)

def test_cut_listing_proves_nothing():
    assert not satisfies("absent:APPL_DB:ROUTE_TABLE:192.0.2.0/24", CITED, FOUND)

def test_no_answer_scores_zero():
    assert sum(code_points({}, {"check": {"format_ok": False}}).values()) == 0

def test_stored_verdict_is_not_paid_twice(monkeypatch):
    calls = []
    monkeypatch.setattr(judge, "judge", lambda case, cause: calls.append(cause) or {"same": True})
    first = score(CASE, record("shut down"), True, [])
    assert score(CASE, record("shut down"), True, [first])["score"] == 5
    assert score(CASE, record("shut down"), False, [first])["score"] == 5   # the free path reads it too
    assert len(calls) == 1
    assert score(CASE, record("cable fault"), False, [first])["score"] is None   # other text, no verdict
    monkeypatch.setattr(judge, "SYSTEM", "a new rule")
    score(CASE, record("shut down"), True, [first])
    assert len(calls) == 2

def test_syslog_line_without_a_colon_is_parsed():
    assert LINE.match("2026 Dec 23 13:31:07.543589 sonic INFO swss#supervisord 2026-12-23 stopped: portmgrd")
def test_summary_with_no_stage_and_no_price(tmp_path):
    run = {"case": "F01", "check": {"answer": {"stage": None}}, "usage": {"cost_usd": None}}
    (tmp_path / "F01-1.json").write_text(json.dumps(run))
    write_summary(tmp_path)
    assert "| F01 | - | None | ? |" in (tmp_path / "summary.md").read_text()
