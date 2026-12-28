"""The allowlist of the raw tool. No switch."""
import subprocess

import pytest

from sonic_doctor import switch
from sonic_doctor.raw_server import allowed, command, shell_line


@pytest.mark.parametrize("argv", [
    ["sonic-db-cli", "CONFIG_DB", "HGETALL", "PORT|Ethernet8"],
    ["sonic-db-cli", "CONFIG_DB", "hgetall", "PORT|Ethernet8"],
    ["show", "interfaces", "status", "Ethernet8"],
    ["show", "interfaces", "counters", "-i", "Ethernet8"],
    ["docker", "exec", "swss", "supervisorctl", "status"],
    ["grep", "Ethernet8", "/var/log/syslog"],
    ["tail", "-n", "50", "/var/log/swss/swss.rec"],
])
def test_reads_are_allowed(argv):
    assert allowed(argv)

@pytest.mark.parametrize("argv", [
    [],
    ["sonic-db-cli", "CONFIG_DB", "HSET", "PORT|Ethernet8", "mtu", "1500"],
    ["sonic-db-cli", "CONFIG_DB", "FLUSHDB", "x"],
    ["sudo", "config", "reload", "-y"],
    ["show", "techsupport"],
    ["show", "interfaces", "status", "Ethernet8;reboot"],
    ["docker", "exec", "swss", "bash"],
    ["docker", "exec", "--privileged", "supervisorctl", "status"],
    ["grep", "admin", "/etc/shadow"],
    ["tail", "-n", "50", "/var/log/syslog", "/etc/shadow"],
])
def test_everything_else_is_refused(argv):
    assert not allowed(argv)

def test_a_word_with_shell_characters_stays_one_word():
    line = shell_line(["grep", "x; sudo reboot", "/var/log/syslog"])
    assert "sudo grep -F -- 'x; sudo reboot' /var/log/syslog | tail -n 201" in line

def test_a_refused_command_never_reaches_the_switch(monkeypatch):
    sent = []
    monkeypatch.setattr(switch, "run", lambda line: sent.append(line) or ("", ""))
    assert command(["sudo", "reboot"])["error"] == "not allowed"
    assert sent == []

@pytest.mark.parametrize("grep_status, ok", [(0, True), (1, True), (2, False)])   # match, no match, failed
def test_a_failed_grep_is_an_error(grep_status, ok):
    fake = f"sudo() {{ return {grep_status}; }}; "
    line = fake + shell_line(["grep", "x", "/var/log/syslog"])
    assert subprocess.run(["bash", "-c", line], check=False).returncode == (0 if ok else 1)

@pytest.mark.parametrize("matches, truncated", [(200, False), (201, True)])
def test_a_cut_grep_says_so(monkeypatch, matches, truncated):
    out = "".join(f"match {i}\n" for i in range(matches))
    monkeypatch.setattr(switch, "run", lambda _: ("", out))
    result = command(["grep", "match", "/var/log/syslog"])
    lines = result["output"].splitlines()
    assert (len(lines), lines[-1], result["truncated"]) == (200, f"match {matches - 1}", truncated)
