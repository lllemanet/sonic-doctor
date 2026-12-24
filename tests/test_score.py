from evals.score import satisfies, score
from sonic_doctor.mcp_server import LINE

T = "@2026-01-01T00:00:00.000000Z"
FOUND = {o["ev"]: o for o in [
    {"ev": "ev:CONFIG_DB:PORT|Ethernet8" + T, "exists": True},
    {"ev": "ev:CONFIG_DB:VLAN_MEMBER|Vlan100|Ethernet12" + T, "exists": False},
    {"ev": "ev:APPL_DB:KEYS_NEIGH_TABLE:Ethernet8*" + T, "keys": [], "more": 0},
    {"ev": "ev:APPL_DB:KEYS_ROUTE_TABLE:*" + T, "keys": [], "more": 3},
]}
CITED = list(FOUND)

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
    assert sum(score({}, {"check": {"format_ok": False}}).values()) == 0

def test_syslog_line_without_a_colon_is_parsed():
    assert LINE.match("2026 Dec 23 13:31:07.543589 sonic INFO swss#supervisord 2026-12-23 stopped: portmgrd")