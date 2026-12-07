"""Tests for planner/calibration_eval.py and planner/ablation_eval.py."""
import numpy as np
import pytest

import planner.api as planner_api
from planner import ablation_eval, calibration_eval
from planner.full_system_eval import run_student
from simulator.profiles import generate_profiles


# ---- calibration evaluation ---------------------------------------------------------------

def test_calibration_eval_is_reproducible():
    first = calibration_eval.run(students=5, seed=3)
    second = calibration_eval.run(students=5, seed=3)
    assert np.array_equal(first["before"], second["before"])
    assert np.array_equal(first["after"], second["after"])


def test_calibration_eval_shapes_and_first_task():
    result = calibration_eval.run(students=5, seed=3, n_tasks=10)
    assert result["before"].shape == result["after"].shape == (5, 10)
    # With no finished task yet the calibrator has nothing to learn from: both predictions are
    # the student's own estimate.
    assert np.allclose(result["before"][:, 0], result["after"][:, 0])


def test_uncalibrated_error_matches_the_students_true_time_factor():
    profile = generate_profiles(1, 5)[0]
    before, _ = calibration_eval.run_student(profile, seed=1, n_tasks=30)
    # |estimate - true| / true = |1 - f| / f for the time factor f of each task's type
    expected = {abs(1 - f) / f for f in profile.time_factor.values()}
    assert all(any(b == pytest.approx(e) for e in expected) for b in before)


def test_calibration_reduces_error_on_the_default_settings():
    summary = calibration_eval.summarise(calibration_eval.run(students=20, seed=42))
    assert summary["after"] < summary["before"]
    assert summary["students_improved"] >= 15


def test_calibration_summary_text_mentions_both_columns():
    text = calibration_eval.format_summary(calibration_eval.summarise(calibration_eval.run(5, 1)))
    assert "before" in text and "after" in text and "all tasks" in text


# ---- ablation ---------------------------------------------------------------------------------

def test_switches_restore_the_original_function():
    original = planner_api._learned
    with ablation_eval.switched(False, False):
        assert planner_api._learned is not original
    assert planner_api._learned is original


def test_switches_restore_the_original_function_after_an_error():
    original = planner_api._learned
    with pytest.raises(RuntimeError):
        with ablation_eval.switched(False, True):
            raise RuntimeError("boom")
    assert planner_api._learned is original


def test_switching_off_both_parts_equals_no_learning():
    """If neither part of learning is kept, giving the planner the full history must change nothing."""
    profile = generate_profiles(1, 42)[0]
    plain = run_student(profile, 42000, False, weeks=2)
    with ablation_eval.switched(False, False):
        neutralised = run_student(profile, 42000, True, weeks=2)
    assert neutralised == plain


def test_ablation_run_covers_every_mode_with_the_same_students():
    rows = ablation_eval.run(students=2, seed=42, weeks=2)
    assert set(rows) == set(ablation_eval.MODES)
    assert all(len(rs) == 2 for rs in rows.values())
    assert [r["due"] for r in rows["full learning"]] == [r["due"] for r in rows["no learning"]]
    assert planner_api._learned.__name__ == "_learned"          # left as it was found


def test_ablation_full_learning_matches_the_full_system_evaluation():
    rows = ablation_eval.run(students=1, seed=42, weeks=2)
    profile = generate_profiles(1, 42)[0]
    assert rows["full learning"][0] == run_student(profile, 42000, True, weeks=2)
    assert rows["no learning"][0] == run_student(profile, 42000, False, weeks=2)
