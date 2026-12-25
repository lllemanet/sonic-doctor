"""The calculation in evals/compare.py, with made-up scores."""
import pytest

from evals.compare import changes, margin


def test_repeats_are_averaged_and_each_case_is_compared_with_itself():
    before = {"F01": [5, 3], "F02": [2], "F03": [5]}
    after = {"F01": [5, 5], "F02": [5]}
    assert changes(before, after) == {"F01": 1, "F02": 3}   # F03 has no run after

def test_margin_is_small_when_the_cases_agree():
    assert margin([0.5, 0.4, 0.6, 0.5]) == pytest.approx(0.08, abs=0.005)
    assert margin([5, -3, 0, 0]) == pytest.approx(3.32, abs=0.005)
