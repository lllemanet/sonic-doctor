"""MCP server with one raw tool: read-only commands, typed as an engineer types them.

The second arm of the bake-off: the same switch, but no trace, no evidence IDs, no unit or time conversion.
"""
import re
import shlex

from mcp.server import MCPServer

from . import switch
from .mcp_server import DBS, MAX, PORT, PORT_SHOW, SHOW, errors_as_result

mcp = MCPServer("sonic-raw", version="0.1")
LOGS = {"/var/log/syslog", "/var/log/swss/swss.rec", "/var/log/swss/sairedis.rec"}
DB_READS = {"KEYS", "HGETALL", "HGET", "EXISTS"}
CONTAINER = re.compile(r"^[a-z][a-z0-9_-]*$")
LOG_MAX = 40_000   # characters; the structured log tools may return 200 lines, so raw logs get room too
GREP_MAX = 200   # matching lines; the newest are kept

def allowed(argv: list[str]) -> bool:
    """Only commands that read. Anything not listed here is refused."""
    match argv:
        case ["sonic-db-cli", db, read, _, *_]:
            return db in DBS and read.upper() in DB_READS
        case ["show", *_]:
            line = " ".join(argv)
            return line in SHOW or any(
                port and PORT.match(port) and line == (f"{show} {port}" if show.endswith("status") else f"{show} -i {port}")
                for show in PORT_SHOW for port in argv[-1:])
        case ["docker", "ps", "-a"]:
            return True
        case ["docker", "exec", name, "supervisorctl", "status"]:
            return bool(CONTAINER.match(name))
        case ["grep", _, path]:
            return path in LOGS
        case ["tail", "-n", count, path]:
            return path in LOGS and count.isdigit()
    return False

def shell_line(argv: list[str]) -> str:
    """The command for the switch. Every word is quoted, so no word can start a second command."""
    if argv[0] == "grep":
        # pipefail: a failed grep must not read as "no match". Status 1 is grep's "no match".
        return f"set -o pipefail; sudo grep -F -- {shlex.join(argv[1:])} | tail -n {GREP_MAX + 1} || [ $? -eq 1 ]"   # one extra line shows a cut
    if argv[0] == "tail":
        return f"sudo {shlex.join(argv)}"
    if argv[0] == "docker" and argv[1] == "exec":
        return f"{shlex.join(argv)} || [ $? -eq 3 ]"   # 3: some program is not running
    return shlex.join(argv)

@mcp.tool()
@errors_as_result
def command(argv: list[str]) -> dict:
    """Run one read-only command on the SONiC switch, given as a list of words. Allowed:
    ["sonic-db-cli", db, "KEYS"|"HGETALL"|"HGET"|"EXISTS", key, ...] with db CONFIG_DB, APPL_DB,
    STATE_DB, ASIC_DB or COUNTERS_DB. CONFIG_DB and STATE_DB keys use '|' (PORT|Ethernet8),
    APPL_DB keys use ':' (PORT_TABLE:Ethernet8).
    ["show", "interfaces", "status"] or ["show", "interfaces", "status", "Ethernet8"];
    ["show", "interfaces", "counters"] or ["show", "interfaces", "counters", "-i", "Ethernet8"];
    "show ip interfaces", "show ip route", "show vlan brief", "show version", as words.
    ["docker", "ps", "-a"]; ["docker", "exec", container, "supervisorctl", "status"].
    Normal on this virtual switch: snmp, pmon, lldp and mgmt-framework are exited, and one-shot
    programs inside a container show EXITED. An EXITED *mgrd, orchagent or syncd is not running.
    ["grep", text, path] and ["tail", "-n", count, path] with path /var/log/syslog,
    /var/log/swss/swss.rec or /var/log/swss/sairedis.rec. grep returns at most the 200 newest matches."""
    if not allowed(argv):
        return {"error": "not allowed", "hint": "use one of the forms in the tool description, word for word"}
    _, out = switch.run(shell_line(argv))
    if argv[0] in ("grep", "tail"):   # logs: keep the newest
        cut = False
        if argv[0] == "grep":
            lines = out.splitlines(keepends=True)
            cut, out = len(lines) > GREP_MAX, "".join(lines[-GREP_MAX:])
        return {"output": out[-LOG_MAX:], "truncated": cut or len(out) > LOG_MAX}
    return {"output": out[:MAX], "truncated": len(out) > MAX}

if __name__ == "__main__":
    mcp.run()   # stdio