"""Load only locally built trusted artifacts; a checksum is not a digital signature."""

import json
from pathlib import Path

import joblib

from ingredient_match.data.download import sha256
from ingredient_match.modeling.recommender import Recommender


def load_model(directory: Path) -> tuple[Recommender, dict]:
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    model_path = directory / "model.joblib"
    if sha256(model_path) != metadata["model_sha256"]:
        raise ValueError("Model checksum mismatch; refusing startup")
    model = joblib.load(model_path)
    if not isinstance(model, Recommender):
        raise TypeError("Unsupported model artifact")
    return model, metadata
