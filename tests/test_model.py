import json
from pathlib import Path

import joblib
import pytest

from ingredient_match.data.download import sha256
from ingredient_match.modeling.artifacts import load_model
from ingredient_match.modeling.recommender import NoMatchError, Recommender


def test_similarity_excludes_source_and_zero_profiles(model: Recommender) -> None:
    result = model.similar("apple", 10)
    assert result["matched_food"]["fdc_id"] == 1
    assert [match["food"]["fdc_id"] for match in result["matches"]] == [2, 3]
    first = result["matches"][0]
    assert first["comparison"]["energy_kcal"]["delta"] == 5
    assert first["comparison"]["fiber_g"]["delta"] is None
    assert sum(first["feature_contributions"].values()) == pytest.approx(
        first["similarity"], abs=1e-5
    )


def test_bad_queries_fail_explicitly(model: Recommender) -> None:
    with pytest.raises(NoMatchError):
        model.similar("zzzzzzzzz", 3)
    with pytest.raises(ValueError, match="no comparable"):
        model.similar("water", 3)
    with pytest.raises(ValueError, match="top_k"):
        model.similar("apple", 0)


def test_artifact_integrity(tmp_path: Path, model: Recommender) -> None:
    path = tmp_path / "model.joblib"
    joblib.dump(model, path)
    (tmp_path / "metadata.json").write_text(
        json.dumps({"model_version": "test", "model_sha256": sha256(path)}), encoding="utf-8"
    )
    loaded, _ = load_model(tmp_path)
    assert loaded.similar("apple", 2) == model.similar("apple", 2)
    path.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="checksum"):
        load_model(tmp_path)
