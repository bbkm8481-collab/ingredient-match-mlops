import numpy as np
import pytest

from ingredient_match.modeling.recommender import Recommender
from ingredient_match.monitoring.drift import compare, population_stability_index


def test_identical_dataset_is_stable(model: Recommender) -> None:
    assert compare(model.foods, model.foods)["drift_detected"] is False


def test_shifted_and_constant_distributions() -> None:
    reference = np.arange(100, dtype=float)
    assert population_stability_index(reference, reference) == pytest.approx(0)
    assert population_stability_index(reference, reference + 1000) > 0.2
    assert population_stability_index(np.zeros(20), np.ones(20)) > 0.2


def test_missingness_changes_are_detected(model: Recommender) -> None:
    changed = [food.model_copy(update={"fiber_g": 2}) for food in model.foods]
    result = compare(model.foods, changed)
    assert result["features"]["fiber_g"]["psi"] is None
    assert result["features"]["fiber_g"]["drift"] is True
