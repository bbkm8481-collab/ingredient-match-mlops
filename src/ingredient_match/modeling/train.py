import argparse
import hashlib
import json
import logging
import os
from pathlib import Path

import joblib
import mlflow
import sklearn

from ingredient_match.data.download import sha256
from ingredient_match.modeling.recommender import Food, ModelConfig, Recommender

LOGGER = logging.getLogger(__name__)


def train(data: Path, config_path: Path, output: Path, tracking_uri: str) -> dict:
    if output.exists():
        raise FileExistsError(f"Artifact directory already exists: {output}; use a new version path")
    document = json.loads(data.read_text(encoding="utf-8"))
    config = ModelConfig.model_validate_json(config_path.read_text(encoding="utf-8"))
    foods = [Food.model_validate(row) for row in document["foods"]]
    model = Recommender(foods, config)
    identity = f"{sha256(data)}:{config.model_dump_json()}:{sklearn.__version__}"
    version = hashlib.sha256(identity.encode()).hexdigest()[:16]
    correct = sum(
        model.foods[model.lookup(food.description)[0]].description == food.description
        for food in model.foods
    )
    metrics = {
        "training_food_count": len(foods),
        "self_description_retrieval": correct / len(foods),
        "nonzero_profile_count": int(model.usable.sum()),
    }
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment("ingredient-match")
    with mlflow.start_run(run_name=f"nutrition-{version}") as run:
        mlflow.log_params({
            "algorithm_version": config.algorithm_version,
            "min_name_score": config.min_name_score,
            "features": ",".join(config.features),
            "data_sha256": sha256(data),
            "sklearn_version": sklearn.__version__,
        })
        mlflow.log_metrics(metrics)
        mlflow.set_tags({
            "model_version": version,
            "git_commit": os.getenv("GIT_COMMIT", "local-uncommitted"),
            "dataset_release": document["manifest"]["source"]["release"],
        })
        output.mkdir(parents=True)
        joblib.dump(model, output / "model.joblib")
        metadata = {
            "model_version": version,
            "model_sha256": sha256(output / "model.joblib"),
            "data_sha256": sha256(data),
            "config": config.model_dump(),
            "metrics": metrics,
            "mlflow_run_id": run.info.run_id,
            "git_commit": os.getenv("GIT_COMMIT", "local-uncommitted"),
            "dataset_manifest": document["manifest"],
        }
        (output / "metadata.json").write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        mlflow.log_artifacts(str(output), artifact_path="model")
    LOGGER.info("Model %s saved to %s; metrics=%s", version, output, metrics)
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and track an immutable model bundle")
    parser.add_argument("--data", type=Path, default=Path("data/processed/ingredients.json"))
    parser.add_argument("--config", type=Path, default=Path("configs/model.json"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/model"))
    parser.add_argument("--tracking-uri", default=os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlruns.db"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    train(args.data, args.config, args.output, args.tracking_uri)


if __name__ == "__main__":
    main()
