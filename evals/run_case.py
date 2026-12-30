"""Run golden set cases and save one folder per run. Then score the runs, unless told not to.

./run -m evals.run_case F02-a F05-a          # these cases once
./run -m evals.run_case --all --repeat 3     # the whole golden set, three times
./run -m evals.run_case F02-a --no-score     # run and save only; score later with evals.score
Each run calls the model and costs credits. A running switch is stopped and reset.
"""
import argparse
import asyncio
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

from mcp import Client

from evals.score import load, score_file, version, write_summary
from sonic_doctor import llm, mcp_server, switch, tracing
from sonic_doctor.agent import ARMS, SYSTEM, check, run

# The model clients read their keys at import. Remove them, so that QEMU and the SSH master,
# which outlive this process, do not inherit them.
for key_name in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"):
    os.environ.pop(key_name, None)

ROOT = pathlib.Path(__file__).resolve().parent.parent
LAB_SCRIPTS = ROOT / "lab"   # vm.sh and wait_ready.sh; the disk images stay in SONIC_LAB_DIR
PRICES = {   # USD per million tokens, checked Dec 27 (OpenRouter Dec 30); the Haiku row is for prompts up to 100K
    "claude-haiku-5-5": {"in": 0.10, "cache_write": 0.125, "cache_read": 0.01, "out": 0.50},
    "claude-sonnet-5-6": {"in": 2.00, "cache_write": 2.50, "cache_read": 0.10, "out": 10.00},
    "claude-opus-5-6": {"in": 4.00, "cache_write": 5.00, "cache_read": 0.20, "out": 20.00},
    "qwen/qwen3.6-35b-a3b": {"in": 0.10, "cache_write": 0.10, "cache_read": 0.025, "out": 0.90},   # parasail/fp8; no write price listed
    "qwen3.6-35b-local": {"in": 0, "cache_write": 0, "cache_read": 0, "out": 0},   # electricity not counted
    "qwen3.5-9b-local": {"in": 0, "cache_write": 0, "cache_read": 0, "out": 0},
}

def lab(script: str, *args: str) -> None:
    subprocess.run([LAB_SCRIPTS / script, *args], check=True)

def usage(start: float, end: float) -> dict:
    """Tokens and cost of the model calls logged between start and end."""
    with open(llm.LOG) as f:
        rows = [r for r in map(json.loads, f)
                if start <= r["ts"] <= end and r["tag"].startswith("step")]   # agent calls only
    result = {key: sum(r[key] for r in rows) for key in ("in", "out", "cache_read", "cache_write")}
    charged = [r.get("cost") for r in rows]
    if charged and None not in charged:   # OpenRouter reports what it charged for each call
        result["cost_usd"] = sum(charged)
    else:
        price = PRICES.get(llm.MODEL)   # None: add the model to PRICES, do not report 0
        result["cost_usd"] = price and sum(result[key] * price[key] for key in price) / 1e6
    result["providers"] = sorted({r["provider"] for r in rows if r.get("provider")})
    result["calls"] = len(rows)
    return result

def effort() -> str | None:
    """The effort the model is sent. A local model gets none, so its runs record none."""
    return None if llm.is_local(llm.MODEL) else llm.EFFORT

async def fingerprint() -> str:
    """A short hash of what the model gets before its first tool call: model, effort, prompt, tools."""
    async with Client(mcp_server.mcp) as client:
        tools = [[t.name, t.description, t.input_schema] for t in (await client.list_tools()).tools]
    given = json.dumps([llm.MODEL, effort(), SYSTEM, tools], sort_keys=True)
    return hashlib.sha256(given.encode()).hexdigest()[:16]

def prepare(case: dict) -> int:
    """A fresh switch with the case's fault in it. Return the boot time in seconds."""
    lab("vm.sh", "stop")
    subprocess.run(["ssh", "-O", "exit", "sonic"], check=False, capture_output=True)  # drop the old SSH master
    lab("vm.sh", "reset")
    lab("vm.sh", "start")
    boot_start = time.time()
    lab("wait_ready.sh", "600")
    boot_seconds = round(time.time() - boot_start)
    for command in case["setup"] + case["inject"]:
        switch.run(command, timeout=120)
    time.sleep(case["settle_seconds"])
    return boot_seconds

def run_case(case: dict, arm: str) -> dict:
    record = {"case": case["id"], "model": llm.MODEL, "arm": arm, "effort": effort()}
    if arm == "structured":   # only these runs are replayed
        record["fingerprint"] = asyncio.run(fingerprint())
    try:
        record["boot_seconds"] = prepare(case)
        record["agent_start"] = time.time()   # tokens.jsonl lines up to agent_end belong to this case
        with tempfile.NamedTemporaryFile("r") as recording:   # the tool server writes it
            with tracing.tracer.start_as_current_span(f"case {case['id']}"):
                record["trace_id"] = tracing.trace_id()
                text, seen, calls = asyncio.run(run(case["question"], arm=arm, recording=recording.name))
            record["recording"] = [json.loads(line) for line in recording]   # every command and its output
        record.update(agent_end=time.time(), text=text, calls=calls)
        record["usage"] = usage(record["agent_start"], record["agent_end"])
        try:
            record["check"] = check(text, seen)
        except (ValueError, TypeError, AttributeError) as e:   # <answer> is not the JSON asked for
            record["check"] = {"format_ok": False, "error": str(e)}   # keep the paid run
    finally:
        lab("vm.sh", "stop")
    return record

def write_feedback(out_dir: pathlib.Path, rows: list[dict]) -> None:
    feedback = [f"## {r['case']}\n{r['text'].partition('<feedback>')[2].partition('</feedback>')[0].strip()}"
                for r in rows if "text" in r]
    (out_dir / "feedback.md").write_text("\n\n".join(feedback) + "\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case_ids", nargs="*")
    parser.add_argument("--all", action="store_true", help="every case in cases.json")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--tools", choices=list(ARMS), default="structured", help="which tool server the agent gets")
    parser.add_argument("--no-score", action="store_true", help="no scoring, no judge calls")
    args = parser.parse_args()
    tracing.start()
    cases, score_versions = load()
    versions = {"golden_set_version": score_versions["golden_set_version"],
                "code_version": version(ROOT / "sonic_doctor")}
    if args.all and args.case_ids:
        sys.exit("name case IDs or pass --all, not both")
    case_ids = list(cases) if args.all else list(dict.fromkeys(args.case_ids))   # --repeat repeats
    unknown = [i for i in case_ids if i not in cases]
    if not case_ids or unknown:   # check all IDs before the first boot; no "run all" by accident
        sys.exit(f"name case IDs or pass --all. unknown: {unknown}\nknown: {' '.join(cases)}")
    out_dir = ROOT / "runs" / time.strftime("%Y%m%dT%H%M%S")
    out_dir.mkdir(parents=True)
    rows, errors_in_a_row = [], 0
    for repeat in range(1, args.repeat + 1):   # whole set first, so a stopped run still covers it
        for case_id in case_ids:
            path = out_dir / f"{case_id}-{repeat}.json"
            try:
                record = run_case(cases[case_id], args.tools)
                errors_in_a_row = 0
            except Exception as e:   # one broken case must not end the batch
                record = {"case": case_id, "error": repr(e)}
                errors_in_a_row += 1
            record.update(versions)
            path.write_text(json.dumps(record, indent=2))   # complete: scoring never changes it
            rows.append(record)
            write_feedback(out_dir, rows)
            result = record.get("error", "")
            if not args.no_score:
                try:
                    row = score_file(path, cases, score_versions, use_model=True)
                    result = row["score"] if row else result
                    write_summary(out_dir)
                except Exception as e:   # the run is saved; evals.score can redo this
                    result = f"not scored: {e!r}"
            print(case_id, repeat, result, f"-> {path.relative_to(ROOT)}", flush=True)
            if errors_in_a_row == 3:   # key, credits or switch: every next case would fail too
                sys.exit("3 errors in a row, stopped")