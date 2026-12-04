"""Judge calibration statistics: linear-weighted kappa and the judge-score mapping."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
import calibrate  # noqa: E402


def test_weighted_kappa_matches_hand_computation():
    # observed 0.75, expected 0.5625 -> (0.75 - 0.5625) / (1 - 0.5625)
    assert calibrate.weighted_kappa([0, 1, 2, 2], [0, 2, 2, 1]) == pytest.approx(0.428571, abs=1e-6)


def test_weighted_kappa_perfect_and_undefined():
    assert calibrate.weighted_kappa([0, 1, 2], [0, 1, 2]) == pytest.approx(1.0)
    assert calibrate.weighted_kappa([2, 2, 2], [2, 2, 2]) is None  # no variation: kappa undefined


@pytest.mark.parametrize("score,level", [(1.0, 2), (0.75, 1), (0.5, 1), (0.49, 0), (0.0, 0)])
def test_judge_faithfulness_levels(score, level):
    assert calibrate.faith_level(score) == level
