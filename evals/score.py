"""Score saved runs: root cause 2, stage 1, valid evidence 1, no fabricated evidence 1.

.venv/bin/python -m evals.score runs/<dir>/*.json       # free: stage and evidence only
./run -m evals.score --judge runs/<dir>/*.json          # also the root cause (costs credits)
"""
import argparse, fnmatch, json, pathlib

CASES = pathlib.Path(__file__).resolve().parent / "cases.json"

def objects(x):
    """Every dict with an "ev" key, at any depth of a tool result."""
    if isinstance(x, dict):
        if isinstance(x.get("ev"), str):
            yield x
        for v in x.values():
            yield from objects(v)
    elif isinstance(x, list):
        for v in x:
            yield from objects(v)

def results(calls: list) -> dict:
    """Evidence ID -> the tool result object that carried it."""
    found = {}
    for call in calls:
        try:
            found.update((o["ev"], o) for o in objects(json.loads(call["result"])))
        except ValueError:
            pass   # plain text, such as a tool error
    return found

def proves_absent(result: dict, db: str, key: str) -> bool:
    source, _, name = result["ev"].removeprefix("ev:").rsplit("@", 1)[0].partition(":")
    if source != db:
        return False
    if name == key:
        return result.get("exists") is False
    if name.startswith("KEYS_") and result.get("more") == 0:   # a complete listing
        return fnmatch.fnmatchcase(key, name.removeprefix("KEYS_")) and key not in result["keys"]
    return False

def satisfies(entry: str, cited: list, found: dict) -> bool:
    real = [c for c in cited if c in found]   # an invented ID proves nothing
    if entry.startswith("absent:"):
        _, db, key = entry.split(":", 2)
        return any(proves_absent(found[c], db, key) for c in real)
    return any(c.rsplit("@", 1)[0] == entry for c in real)

def score(case: dict, record: dict) -> dict:
    """The points that need no model. root_cause is added by the judge."""
    answer = record.get("check", {}).get("answer")
    if not answer:   # no parsable answer: nothing to give points for
        return {"root_cause": 0, "stage": 0, "evidence": 0, "no_fabricated": 0}
    cited, found = answer.get("evidence", []), results(record["calls"])
    return {
        "stage": int(answer.get("stage") == case["expected"]["stage"]),
        "evidence": int(all(any(satisfies(entry, cited, found) for entry in fact)
                            for fact in case["expected"]["must_cite"])),
        "no_fabricated": int(not record["check"]["fabricated"]),
    }

def total(points: dict):
    """0 to 5, or None while the root cause is not judged."""
    return sum(points.values()) if "root_cause" in points else None

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+", type=pathlib.Path)
    parser.add_argument("--judge", action="store_true")
    args = parser.parse_args()
    cases = {c["id"]: c for c in json.loads(CASES.read_text())}
    for path in args.files:
        record = json.loads(path.read_text())
        case = cases[record["case"]]
        points = score(case, record)
        if args.judge and "root_cause" not in points:
            from .judge import judge   # needs the API key
            verdict = judge(case, record["check"]["answer"]["root_cause"])
            points["root_cause"] = 2 if verdict["same"] else 0
            print(path.name, "judge:", verdict["reason"])
        print(path.name, total(points), points)