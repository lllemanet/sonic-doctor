"""The calculation in evals/compare.py, with made-up scores."""
import pytest

from evals.compare import changes, describe, margin
from sonic_doctor.agent import REFUSED, TOKEN_BUDGET


def test_repeats_are_averaged_and_each_case_is_compared_with_itself():
    before = {"F01": [5, 3], "F02": [2], "F03": [5]}
    after = {"F01": [5, 5], "F02": [5]}
    assert changes(before, after) == {"F01": 1, "F02": 3}   # F03 has no run after

def test_margin_is_small_when_the_cases_agree():
    assert margin([0.5, 0.4, 0.6, 0.5]) == pytest.approx(0.08, abs=0.005)
    assert margin([5, -3, 0, 0]) == pytest.approx(3.32, abs=0.005)

def test_the_summary_names_the_arm_and_counts_stopped_runs(capsys):
    run = {"arm": "raw", "effort": "medium", "usage": {"cost_usd": 0.01, "calls": 2},
           "agent_start": 0, "agent_end": 5, "row": None, "calls": [], "text": TOKEN_BUDGET}
    describe("after", [run, {**run, "text": REFUSED}])
    out = capsys.readouterr().out
    assert "arm raw, effort medium" in out
    assert "1 at the token budget, 1 refused" in out

def test_the_mean_score_leaves_out_runs_without_one(capsys):
    run = {"usage": {"cost_usd": 0.01, "calls": 2}, "agent_start": 0, "agent_end": 5, "calls": [], "text": ""}
    rows = [{"score": 5}, {"score": 5}, {"score": 5}, {"score": 5}, {"score": 5}, {"score": 5}, {"score": 4},
            {"score": None}, None]   # not judged yet, never scored
    describe("after", [{**run, "row": row} for row in rows])
    out = capsys.readouterr().out
    assert "mean score 4.86 of 5" in out
    assert "2 without a score" in out
