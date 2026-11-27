import argparse
import json
from pathlib import Path

import numpy as np

from ingredient_match.data.download import sha256
from ingredient_match.modeling.recommender import COMPARISON, Food


def population_stability_index(reference: np.ndarray, current: np.ndarray) -> float:
    if not reference.size or not current.size:
        raise ValueError("PSI requires nonempty reference and current observations")
    if not np.isfinite(reference).all() or not np.isfinite(current).all():
        raise ValueError("PSI requires finite observations")
    quantiles = np.unique(np.quantile(reference, np.linspace(0, 1, 11)))
    if len(quantiles) == 1:
        center = float(quantiles[0])
        width = max(abs(center) * 0.01, 0.01)
        quantiles = np.array([center - width, center + width])
    bins = np.concatenate(([-np.inf], quantiles, [np.inf]))
    expected = np.histogram(reference, bins=bins)[0].astype(float) + 1e-6
    observed = np.histogram(current, bins=bins)[0].astype(float) + 1e-6
    expected /= expected.sum()
    observed /= observed.sum()
    return float(np.sum((observed - expected) * np.log(observed / expected)))


def compare(reference: list[Food], current: list[Food], threshold: float = 0.2) -> dict:
    if not reference or not current or not 0 < threshold:
        raise ValueError("Datasets must be nonempty and threshold positive")
    results = {}
    for feature in COMPARISON:
        left = [getattr(food, feature) for food in reference]
        right = [getattr(food, feature) for food in current]
        left_present = np.array([value for value in left if value is not None], dtype=float)
        right_present = np.array([value for value in right if value is not None], dtype=float)
        missing_delta = abs(
            (1 - len(left_present) / len(left)) - (1 - len(right_present) / len(right))
        )
        psi = (
            population_stability_index(left_present, right_present)
            if left_present.size and right_present.size
            else None
        )
        results[feature] = {
            "psi": psi,
            "missing_fraction_delta": missing_delta,
            "drift": (psi is not None and psi > threshold) or missing_delta > 0.1,
        }
    return {
        "method": "reference-quantile PSI with additive smoothing",
        "threshold": threshold,
        "reference_count": len(reference),
        "current_count": len(current),
        "features": results,
        "drift_detected": any(item["drift"] for item in results.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline nutrient-dataset drift check")
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("reports/drift.json"))
    parser.add_argument("--fail-on-drift", action="store_true")
    args = parser.parse_args()
    reference = json.loads(args.reference.read_text(encoding="utf-8"))
    current = json.loads(args.current.read_text(encoding="utf-8"))
    report = compare(
        [Food.model_validate(row) for row in reference["foods"]],
        [Food.model_validate(row) for row in current["foods"]],
    )
    report.update({
        "reference_sha256": sha256(args.reference),
        "current_sha256": sha256(args.current),
        "same_dataset": sha256(args.reference) == sha256(args.current),
    })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if args.fail_on_drift and report["drift_detected"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
