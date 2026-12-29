import json
import os
import re
import shlex
import subprocess
from datetime import datetime, timedelta

TS = "date -u +%Y-%m-%dT%H:%M:%S.%6NZ"

def save_to_recording(**entry) -> None:
    """Keep a command and what came back, so that a test can answer it again without a switch."""
    if path := os.getenv("SWITCH_RECORDING"):
        with open(path, "a") as f:
            f.write(json.dumps(entry) + "\n")

def run(cmd: str, timeout: int = 30) -> tuple[str, str]:
    """Run cmd on the switch. Return (switch UTC time just before cmd, stdout)."""
    try:
        p = subprocess.run(["ssh", "sonic", f"{TS}; {cmd}"],
                           check=False, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:   # callers handle RuntimeError only
        error = f"no answer from the switch in {timeout} s"
        save_to_recording(cmd=cmd, error=error)
        raise RuntimeError(error) from None
    ts, _, out = p.stdout.partition("\n")
    if p.returncode != 0:
        error = p.stderr.strip() or f"exit {p.returncode}"
        save_to_recording(cmd=cmd, error=error)
        raise RuntimeError(error)
    save_to_recording(cmd=cmd, ts=ts.strip(), out=out)
    return ts.strip(), out

def shell_quote(s: str) -> str:
    return shlex.quote(s)      # keys contain | and :, so always quote

def evidence_id(source: str, key: str, ts: str) -> str:
    """ev:<source>:<key>@<UTC ISO, microseconds>Z. No whitespace anywhere in the ID."""
    return f"ev:{source}:{re.sub(r'\s+', '_', key.strip())}@{ts}"

SYSLOG_TIME_FORMAT = "%Y %b %d %H:%M:%S.%f"      # 2026 Dec 20 10:04:58.882310
REC_TIME_FORMAT = "%Y-%m-%d.%H:%M:%S.%f"         # 2026-12-20.10:04:58.882310
_utc_offset = None

def switch_utc_offset() -> timedelta:
    """The switch's offset from UTC, read once (date +%z prints e.g. +0200)."""
    global _utc_offset
    if _utc_offset is None:
        _, out = run("date +%z")
        text = out.strip()
        if not re.fullmatch(r"[+-]\d{4}", text):
            raise RuntimeError(f"cannot read the switch's UTC offset: {text!r}")
        sign = 1 if text[0] == "+" else -1
        _utc_offset = sign * timedelta(hours=int(text[1:3]), minutes=int(text[3:5]))
    return _utc_offset

def to_utc(local_time: str, time_format: str) -> str:
    """Switch local time (syslog or .rec) -> '2026-12-20T10:04:58.882310Z'."""
    if "." not in local_time.rpartition(":")[2]:   # no fraction of a second
        time_format = time_format.removesuffix(".%f")
    local = datetime.strptime(local_time, time_format)
    return (local - switch_utc_offset()).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
