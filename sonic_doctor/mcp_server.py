import ast
import functools
import re

from mcp.server import MCPServer

from . import switch

mcp = MCPServer("sonic", version="0.1", log_level="WARNING")   # INFO would reach any importer's output
DBS = {"CONFIG_DB", "APPL_DB", "STATE_DB", "ASIC_DB", "COUNTERS_DB"}
SHOW = {"show interfaces status", "show ip interfaces", "show ip route",
        "show vlan brief", "show version", "show interfaces counters"}
MAX = 6000   # characters per tool result
PORT_SHOW = {"show interfaces status", "show interfaces counters"}
PORT = re.compile(r"^Ethernet\d+$")
REC_FILES = {"sairedis": "/var/log/swss/sairedis.rec", "swss": "/var/log/swss/swss.rec"}

from .keymap import KEYMAP

# SAI attribute -> (DB field, function from SAI value to DB value)
SAI_TO_FIELD = {
    "SAI_PORT_ATTR_ADMIN_STATE": ("admin_status", lambda v: "up" if v == "true" else "down"),
    "SAI_PORT_ATTR_MTU":         ("mtu", lambda v: str(int(v) - 22)),   # Ethernet 14 + VLAN 4 + FCS 4
    "SAI_PORT_ATTR_SPEED":       ("speed", str),
}

def asic_as_fields(asic_fields: dict) -> dict:
    return {field: convert(asic_fields[attr])
            for attr, (field, convert) in SAI_TO_FIELD.items() if attr in asic_fields}

def errors_as_result(tool):
    """A switch that cannot be reached is a result the model can read, not an exception."""
    @functools.wraps(tool)   # keeps the signature and docstring MCP builds the tool from
    def wrapper(*args, **kwargs):
        try:
            return tool(*args, **kwargs)
        except RuntimeError as e:
            return {"error": str(e)}
    return wrapper

def _hget(db: str, key: str) -> dict:
    ts, out = switch.run(f"sonic-db-cli {db} HGETALL {switch.shell_quote(key)}")
    fields = ast.literal_eval(out.strip() or "{}")
    return {"ev": switch.evidence_id(db, key, ts), "key": key, "exists": bool(fields), "fields": fields}

@mcp.tool()
@errors_as_result
def trace(kind: str, port: str, prefix: str = "") -> dict:
    """Follow one object through CONFIG_DB -> APPL_DB -> STATE_DB -> ASIC_DB and report
    fields that differ between layers. kind: 'port', or 'intf_ip' with prefix (10.10.8.1/31).
    Use this first for a port or interface IP problem. ASIC_DB "fields" are the raw SAI values;
    "as_db_fields" and the ASIC_DB values in "differs" are converted from them (mtu = SAI MTU - 22)."""
    if kind not in KEYMAP:
        return {"error": f"kind must be one of {sorted(KEYMAP)}"}
    if kind == "intf_ip" and not prefix:
        return {"error": "intf_ip needs prefix, e.g. 10.10.8.1/31"}
    layers = {db: _hget(db, key_pattern.format(port=port, prefix=prefix))
              for db, key_pattern in KEYMAP[kind].items()}

    # name -> OID: orchagent keeps the port's OID in COUNTERS_DB
    ts, oid = switch.run(f"sonic-db-cli COUNTERS_DB HGET COUNTERS_PORT_NAME_MAP {switch.shell_quote(port)}")
    oid = oid.strip()
    layers["PORT_OID"] = {"ev": switch.evidence_id("COUNTERS_DB", f"COUNTERS_PORT_NAME_MAP:{port}", ts),
                          "value": oid or None}
    asic = None
    if oid and kind == "port":
        asic = _hget("ASIC_DB", f"ASIC_STATE:SAI_OBJECT_TYPE_PORT:{oid}")
    elif oid:   # find the router interface bound to this port
        _, keys = switch.run("sonic-db-cli ASIC_DB KEYS 'ASIC_STATE:SAI_OBJECT_TYPE_ROUTER_INTERFACE:*'")
        for k in keys.split():
            h = _hget("ASIC_DB", k)
            if h["fields"].get("SAI_ROUTER_INTERFACE_ATTR_PORT_ID") == oid:
                asic = h
                break
    if asic:
        asic["as_db_fields"] = asic_as_fields(asic["fields"])   # converted, not read from the DB
    layers["ASIC_DB"] = asic or {"exists": False, "note": "no ASIC object found for this port OID"}

    differs = {}
    for f in ("mtu", "admin_status", "speed", "oper_status"):
        vals = {db: l["fields"][f] for db, l in layers.items() if f in l.get("fields", {})}
        if asic and f in asic["as_db_fields"]:
            vals["ASIC_DB"] = asic["as_db_fields"][f]
        if len(set(vals.values())) > 1:
            differs[f] = vals
    return {"layers": layers, "differs": differs}

@mcp.tool()
@errors_as_result
def db_keys(db: str, pattern: str) -> dict:
    """List keys in a SONiC DB matching a glob, max 50. Use before db_get when
    you do not know the exact key. Examples: CONFIG_DB 'PORT|*', APPL_DB 'PORT_TABLE:*'."""
    if db not in DBS:
        return {"error": f"unknown db {db}; use one of {sorted(DBS)}"}
    ts, out = switch.run(f"sonic-db-cli {db} KEYS {switch.shell_quote(pattern)}")
    keys = sorted(out.split())
    return {"ev": switch.evidence_id(db, f"KEYS {pattern}", ts), "keys": keys[:50],
            "more": max(0, len(keys) - 50)}

@mcp.tool()
@errors_as_result
def db_get(db: str, key: str, fields: list[str] | None = None) -> dict:
    """Read one SONiC DB hash, or only the listed fields (e.g. ["mtu", "admin_status"]). Separators: CONFIG_DB and STATE_DB use '|'
    (PORT|Ethernet8), APPL_DB uses ':' (PORT_TABLE:Ethernet8). Cite the returned ev."""
    if db not in DBS:
        return {"error": f"unknown db {db}; use one of {sorted(DBS)}"}
    ts, out = switch.run(f"sonic-db-cli {db} HGETALL {switch.shell_quote(key)}")
    allf = ast.literal_eval(out.strip() or "{}")
    picked = {f: allf[f] for f in fields if f in allf} if fields else allf
    res = {"ev": switch.evidence_id(db, key, ts), "exists": bool(allf), "fields": picked}
    if fields and len(picked) < len(fields):
        res["missing"] = [f for f in fields if f not in allf]
    if not allf:
        res["hint"] = "key not found; check the separator or use db_keys"
    return res

@mcp.tool()
@errors_as_result
def command_show(cmd: str, port: str = "") -> dict:
    """Run one allowed SONiC show command, exactly as written: show interfaces status,
    show ip interfaces, show ip route, show vlan brief, show version, show interfaces counters.
    Optional port (e.g. Ethernet8) narrows show interfaces status and counters to one port."""
    if cmd not in SHOW:
        return {"error": "not allowed", "allowed": sorted(SHOW)}
    if port:
        if cmd not in PORT_SHOW or not PORT.match(port):
            return {"error": "port works only with show interfaces status/counters, e.g. Ethernet8"}
        cmd = f"{cmd} {port}" if cmd.endswith("status") else f"{cmd} -i {port}"
    ts, out = switch.run(cmd)
    return {"ev": switch.evidence_id("SHOW", cmd, ts), "output": out[:MAX], "truncated": len(out) > MAX}

@mcp.tool()
@errors_as_result
def service_status(container: str = "swss") -> dict:
    """State of every SONiC container, and of the processes inside one of them (default swss,
    which runs orchagent, portmgrd and the other *mgrd). Use this when a value is in CONFIG_DB
    but a later layer does not have it. A container that is not running lists no processes.
    Normal on this virtual switch: snmp, pmon, lldp and mgmt-framework are exited, and one-shot
    programs inside a container show EXITED. An EXITED *mgrd, orchagent or syncd is not running."""
    ts, out = switch.run("docker ps -a --format '{{.Names}}|{{.State}}|{{.Status}}'")
    containers = {}
    for line in out.splitlines():
        name, state, status = line.split("|", 2)
        containers[name] = {"ev": switch.evidence_id("SERVICE", name, ts), "state": state, "status": status}
    if container not in containers:   # also keeps any other text out of the shell
        return {"error": f"unknown container {container}", "containers": containers}
    processes = {}
    if containers[container]["state"] == "running":
        # supervisorctl exits 3 when any program is not running: still a valid answer
        try:
            ts, out = switch.run(f"docker exec {container} supervisorctl status || [ $? -eq 3 ]")
        except RuntimeError as e:   # keep the container states already read
            return {"containers": containers, "error": str(e)}
        for line in out.splitlines():
            name, state, *detail = line.split(maxsplit=2)
            processes[name] = {"ev": switch.evidence_id("SERVICE", f"{container}/{name}", ts),
                               "state": state, "detail": " ".join(detail)}
    return {"containers": containers, "processes": processes}

LINE = re.compile(r"^(\d{4} \w{3} +\d+ [\d:.]+) \S+ (\w+) ([\w#.-]+)(?:\[\d+\])?:? (.*)$")

@mcp.tool()
def log_tail(lines: int = 50, contains: list[str] | str = "") -> dict:
    """Last syslog lines (max 200). contains: one string or a list; a line must contain ALL of them,
    each as a whole word (Ethernet8 does not match Ethernet84). To follow one port's MTU use
    contains=["Ethernet8", "MTU"]. Result has total_matches, so you know if older lines were cut."""
    n = min(max(lines, 1), 200)
    terms = [contains] if isinstance(contains, str) else list(contains)
    terms = [t for t in terms if t][:5]
    if terms:
        cmd = f"sudo grep -Fw -- {switch.shell_quote(terms[0])} /var/log/syslog" + \
              "".join(f" | grep -Fw -- {switch.shell_quote(t)}" for t in terms[1:]) + " | tail -n 5000"
    else:
        cmd = f"sudo tail -n {n} /var/log/syslog"
    try:
        switch.switch_utc_offset()   # to_utc needs it; fail here, not after the read
        _, out = switch.run(cmd)
    except RuntimeError as e:   # SSH or sudo failure: a result the model can read
        return {"lines": [], "error": str(e)}
    items, rows = [], out.splitlines()
    total = len(rows) if terms else None
    for line in rows[-n:]:
        m = LINE.match(line)
        if m:
            ts, sev, prog, msg = m.groups()
            items.append({"ev": switch.evidence_id("SYSLOG", prog, switch.to_utc(ts, switch.SYSLOG_TIME_FORMAT)), "sev": sev, "msg": msg[:300]})
    res = {"lines": items}
    if total is not None:
        res["total_matches"] = total if total < 5000 else "5000+"
    return res

@mcp.tool()
def sairedis_rec_tail(log: str, lines: int = 50, contains: str = "") -> dict:
    """Last records of sairedis.rec (SAI calls) or swss.rec (what orchagent consumed).
    log: 'sairedis' or 'swss'. contains: optional fixed string, e.g. an OID,
    'SAI_OBJECT_TYPE_ROUTE_ENTRY' or 'PORT_TABLE:Ethernet8'."""
    if log not in REC_FILES:
        return {"error": "log must be 'sairedis' or 'swss'"}
    n = min(max(lines, 1), 200)
    path = REC_FILES[log]
    cmd = f"sudo grep -F -- {switch.shell_quote(contains)} {path} | tail -n {n}" \
          if contains else f"sudo tail -n {n} {path}"
    try:
        switch.switch_utc_offset()     # to_utc needs it; fail here, not after the read
        _, out = switch.run(cmd)
    except RuntimeError as e:          # includes grep finding nothing
        return {"records": [], "error": str(e)}
    records = []
    for line in out.splitlines():
        timestamp, _, record = line.partition("|")   # 2026-12-20.09:40:12.104211|c|SAI_OBJECT_TYPE_...
        op_and_key = "|".join(record.split("|")[:2])
        try:
            ts = switch.to_utc(timestamp, switch.REC_TIME_FORMAT)
        except ValueError:                 # not a record line
            continue
        records.append({"ev": switch.evidence_id(f"{log.upper()}_REC", op_and_key, ts),
                        "record": record[:500]})
    return {"records": records}

if __name__ == "__main__":
    mcp.run()   # stdio