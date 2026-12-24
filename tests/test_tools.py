"""Tool tests with a fake switch."""
from sonic_doctor import mcp_server, switch

TS = "2026-12-24T12:00:00.000000Z"

def fake(monkeypatch, *outputs: str) -> list[str]:
    """switch.run returns the outputs in order. The list returned collects the commands."""
    commands, left = [], list(outputs)
    def run(cmd):
        commands.append(cmd)
        return TS, left.pop(0)
    monkeypatch.setattr(switch, "run", run)
    return commands

def test_service_status_reads_containers_and_processes(monkeypatch):
    commands = fake(monkeypatch, "swss|running|Up 20 seconds\nsnmp|exited|Exited (0) 4 days ago\n",
         "portmgrd                         STOPPED   Dec 24 12:56 PM\n"
         "countersyncd                     STARTING  \n")
    result = mcp_server.service_status()
    assert result["containers"]["snmp"]["state"] == "exited"
    assert result["processes"]["portmgrd"] == {
        "ev": f"ev:SERVICE:swss/portmgrd@{TS}", "state": "STOPPED", "detail": "Dec 24 12:56 PM"}
    assert result["processes"]["countersyncd"]["detail"] == ""
    assert commands[1].endswith("|| [ $? -eq 3 ]")   # exit 3: some program is not running

def test_service_status_keeps_containers_when_processes_cannot_be_read(monkeypatch):
    def run(cmd):
        if cmd.startswith("docker exec"):
            raise RuntimeError("exit 1")
        return TS, "swss|running|Up 20 seconds\n"
    monkeypatch.setattr(switch, "run", run)
    result = mcp_server.service_status()
    assert result["containers"]["swss"]["state"] == "running"
    assert result["error"] == "exit 1"

def test_service_status_stopped_container_has_no_processes(monkeypatch):
    commands = fake(monkeypatch, "swss|exited|Exited (0) 1 minute ago\n")
    assert mcp_server.service_status()["processes"] == {}
    assert len(commands) == 1

def test_service_status_runs_nothing_for_an_unknown_container(monkeypatch):
    commands = fake(monkeypatch, "swss|running|Up 20 seconds\n")
    assert "error" in mcp_server.service_status("swss; reboot")
    assert len(commands) == 1
