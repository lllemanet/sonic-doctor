"""Compare two run folders case by case, or the repeats of one folder with each other.

.venv/bin/python -m evals.compare runs/<before> runs/<after>
.venv/bin/python -m evals.compare runs/<folder>     # nothing changed between repeats: shows pure luck
"""
import itertools
import json
import pathlib
import statistics
import sys

from evals.score import read_scores
from sonic_doctor.agent import REFUSED, STEP_LIMIT, TOKEN_BUDGET

VERSIONS = ("golden_set_version", "scorer_version", "judge_version")   # must be equal
SETUP = ("model", "golden_set_version", "code_version", "docs_version", "arm", "effort")   # of the run; shown, may differ

def load(run_dir: pathlib.Path) -> list[dict]:
    """The run records, each with its repeat number and its latest score row."""
    rows = {row["file"]: row for row in read_scores(run_dir)}
    return [{**json.loads(path.read_text()), "repeat": path.stem.rsplit("-", 1)[1], "row": rows.get(path.name)}
            for path in sorted(run_dir.glob("*-*.json"))]

def scores(records: list[dict]) -> dict[str, list[int]]:
    """Case -> the scores of its repeats."""
    by_case: dict[str, list[int]] = {}
    for record in records:
        if record["row"] and record["row"]["score"] is not None:
            by_case.setdefault(record["case"], []).append(record["row"]["score"])
    return by_case

def changes(before: dict[str, list[int]], after: dict[str, list[int]]) -> dict[str, float]:
    """Idea 1: case -> mean score after minus mean score before."""
    return {case: statistics.mean(after[case]) - statistics.mean(before[case])
            for case in before if case in after}

def margin(values: list[float]) -> float:
    """Idea 2: how far luck can move the mean of these changes."""
    return 2 * statistics.stdev(values) / len(values) ** 0.5

def report(title: str, before: dict[str, list[int]], after: dict[str, list[int]]) -> None:
    by_case = changes(before, after)
    values = list(by_case.values())
    if not values:
        sys.exit(f"{title}: no case has a score on both sides")
    print(f"\n{title}")
    for case, change in by_case.items():
        if change:
            print(f"  {case:6} {before[case]} -> {after[case]}  {change:+.2f}")
    missing = sorted((before.keys() | after.keys()) - by_case.keys())
    if missing:
        print(f"  NOT COMPARED, no score on one side: {' '.join(missing)}")
    print(f"  no change in {values.count(0)} of {len(values)} cases")
    print(f"  mean change {sum(values):+.2f} / {len(values)} = {statistics.mean(values):+.2f}")
    if len(values) < 10:
        print("  margin: not calculated, too few cases")
    else:
        print(f"  margin 2 * {statistics.stdev(values):.2f} / sqrt({len(values)}) = {margin(values):.2f}")

def describe(name: str, records: list[dict]) -> None:
    """What ran, what it cost and how long it took."""
    runs = [r for r in records if "usage" in r]   # a failed run has no usage
    costs = [r["usage"]["cost_usd"] for r in runs]
    cost = "unknown" if None in costs else f"{statistics.mean(costs):.5f} USD"
    seconds = statistics.median(r["agent_end"] - r["agent_start"] for r in runs)
    model_calls = statistics.mean(r["usage"]["calls"] for r in runs)
    scored = [r["row"]["score"] for r in runs if r["row"] and r["row"]["score"] is not None]
    mean_score = f"mean score {statistics.mean(scored):.2f} of 5" if scored else "no scored run"
    unscored = len(runs) - len(scored)
    step_limit = sum(r["text"] == STEP_LIMIT for r in runs)
    token_budget = sum(r["text"] == TOKEN_BUDGET for r in runs)
    refused = sum(r["text"] == REFUSED for r in runs)
    searches = sum(call["tool"] == "search_docs" for r in runs for call in r["calls"])
    print(f"\n{name}")
    for setup in sorted({", ".join(f"{key} {r.get(key)}" for key in SETUP) for r in runs}):
        print(f"  {setup}")
    print(f"  {len(runs)} runs, {len(records) - len(runs)} failed, {unscored} without a score, "
          f"{step_limit} at the step limit, {token_budget} at the token budget, {refused} refused")
    print(f"  per run: {cost}, {seconds:.0f} s, {model_calls:.1f} model calls")
    print(f"  {mean_score}")
    print(f"  {searches} document searches in all runs")

if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    folders = [load(pathlib.Path(arg)) for arg in sys.argv[1:]]
    versions = {tuple(r["row"][key] for key in VERSIONS) for side in folders for r in side if r["row"]}
    if len(versions) != 1:
        sys.exit(f"not scored, or scored with different versions. Score both folders again: {versions}")
    if len(folders) == 1:
        repeats = sorted({r["repeat"] for r in folders[0]})
        if len(repeats) < 2:
            sys.exit("one folder needs at least two repeats")
        for first, second in itertools.combinations(repeats, 2):
            report(f"repeat {first} -> repeat {second}",
                   scores([r for r in folders[0] if r["repeat"] == first]),
                   scores([r for r in folders[0] if r["repeat"] == second]))
    else:
        before, after = folders
        cases_before, cases_after = ({r["case"] for r in side} for side in folders)
        if cases_before ^ cases_after:
            print(f"NOT COMPARED, only in one folder: {' '.join(sorted(cases_before ^ cases_after))}")
        shared = cases_before & cases_after
        before, after = ([r for r in side if r["case"] in shared] for side in (before, after))
        report("before -> after", scores(before), scores(after))
        describe("before", before)
        describe("after", after)
