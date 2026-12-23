"""Run golden set cases: clean switch, setup, inject, ask the agent, save the run.

./run -m evals.run_case F02-a F05-a
Each case calls the model and costs credits. A running switch is stopped and reset.
"""
import asyncio, json, os, pathlib, subprocess, sys, time
from sonic_doctor import switch
from sonic_doctor.agent import run, check

# The model client read the key at import. Remove it, so that QEMU and the SSH master,
# which outlive this process, do not inherit it.
os.environ.pop("ANTHROPIC_API_KEY", None)

ROOT = pathlib.Path(__file__).resolve().parent.parent
LAB_SCRIPTS = ROOT / "lab"   # vm.sh and wait_ready.sh; the disk images stay in SONIC_LAB_DIR
CASES = ROOT / "evals" / "cases.json"

def lab(script: str, *args: str) -> None:
    subprocess.run([LAB_SCRIPTS / script, *args], check=True)

def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()

def golden_set_version() -> str:
    """The last commit that changed cases.json, marked if the file differs from it."""
    commit = git("log", "-1", "--format=%h", "--", str(CASES))
    return commit + ("-modified" if git("status", "--porcelain", "--", str(CASES)) else "")

def run_case(case: dict) -> dict:
    record = {"case": case["id"], "golden_set_version": golden_set_version()}
    lab("vm.sh", "stop")
    subprocess.run(["ssh", "-O", "exit", "sonic"], capture_output=True)  # drop the old SSH master
    lab("vm.sh", "reset")
    try:
        lab("vm.sh", "start")
        boot_start = time.time()
        lab("wait_ready.sh", "600")
        record["boot_seconds"] = round(time.time() - boot_start)
        for command in case["setup"] + case["inject"]:
            switch.run(command, timeout=120)
        time.sleep(case["settle_seconds"])
        record["agent_start"] = time.time()   # tokens.jsonl lines up to agent_end belong to this case
        text, seen, calls = asyncio.run(run(case["question"]))
        record.update(agent_end=time.time(), text=text, calls=calls)
        try:
            record["check"] = check(text, seen)
        except (ValueError, TypeError, AttributeError) as e:   # <answer> is not the JSON asked for
            record["check"] = {"format_ok": False, "error": str(e)}   # keep the paid run
    finally:
        lab("vm.sh", "stop")
    return record

if __name__ == "__main__":
    cases = {c["id"]: c for c in json.loads(CASES.read_text())}
    case_ids = sys.argv[1:]
    unknown = [i for i in case_ids if i not in cases]
    if not case_ids or unknown:   # check all IDs before the first boot; no "run all" by accident
        sys.exit(f"usage: ./run -m evals.run_case <case ID>...  unknown: {unknown}\n"
                 f"known: {' '.join(cases)}")
    out_dir = ROOT / "runs" / time.strftime("%Y%m%dT%H%M%S")
    out_dir.mkdir(parents=True)
    for case_id in case_ids:
        record = run_case(cases[case_id])
        path, n = out_dir / f"{case_id}.json", 2
        while path.exists():   # the same ID given again: keep every result
            path, n = out_dir / f"{case_id}-{n}.json", n + 1
        path.write_text(json.dumps(record, indent=2))
        print(case_id, f"boot {record['boot_seconds']} s", record["check"], f"-> {path.relative_to(ROOT)}")
