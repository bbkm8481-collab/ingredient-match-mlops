"""Validate USDA nutrition per 100 g and write a deterministic dataset with provenance."""

import argparse
import json
import logging
import math
import tempfile
from pathlib import Path
from zipfile import ZipFile

from ingredient_match.data.download import sha256

LOGGER = logging.getLogger(__name__)
NUTRIENTS = {
    1003: ("protein_g", "g"),
    1004: ("fat_g", "g"),
    1005: ("carbohydrate_g", "g"),
    1079: ("fiber_g", "g"),
    1093: ("sodium_mg", "mg"),
}
ENERGY_IDS = (2047, 1008, 2048)
REQUIRED = ("protein_g", "fat_g", "carbohydrate_g", "energy_kcal")
# USDA calculates this as 100 - (water + protein + fat + ash), so measurement error can
# produce small negative values. Larger negatives are treated as data errors.
CARBOHYDRATE_BY_DIFFERENCE = 1005
CARBOHYDRATE_NEGATIVE_TOLERANCE = -1.0


def clean_foods(foods: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    rows, excluded, adjusted = [], [], []
    seen: set[int] = set()
    for food in foods:
        fdc_id = food["fdcId"]
        if type(fdc_id) is not int or fdc_id <= 0 or fdc_id in seen:
            raise ValueError(f"Invalid or duplicate FDC ID: {fdc_id}")
        seen.add(fdc_id)
        if food["dataType"] != "Foundation":
            raise ValueError(f"Unexpected data type for FDC {fdc_id}")
        description = " ".join(food["description"].split())
        if not description:
            raise ValueError(f"Empty description for FDC {fdc_id}")
        values: dict[int, float] = {}
        for entry in food["foodNutrients"]:
            nutrient = entry["nutrient"]
            nutrient_id = nutrient["id"]
            if nutrient_id not in NUTRIENTS and nutrient_id not in ENERGY_IDS:
                continue
            expected_unit = "kcal" if nutrient_id in ENERGY_IDS else NUTRIENTS[nutrient_id][1]
            if nutrient["unitName"].lower() != expected_unit:
                raise ValueError(f"Unexpected unit for FDC {fdc_id}, nutrient {nutrient_id}")
            if nutrient_id in values:
                raise ValueError(f"Duplicate nutrient {nutrient_id} for FDC {fdc_id}")
            amount = entry.get("amount")
            if amount is None:
                continue
            if type(amount) not in (int, float) or not math.isfinite(amount):
                raise ValueError(f"Invalid amount for FDC {fdc_id}, nutrient {nutrient_id}")
            if amount < 0:
                if nutrient_id != CARBOHYDRATE_BY_DIFFERENCE or amount < CARBOHYDRATE_NEGATIVE_TOLERANCE:
                    raise ValueError(f"Invalid amount for FDC {fdc_id}, nutrient {nutrient_id}")
                adjusted.append({"fdc_id": fdc_id, "nutrient_id": nutrient_id, "original": amount})
                amount = 0.0
            values[nutrient_id] = float(amount)
        row = {"fdc_id": fdc_id, "description": description}
        row.update({name: values.get(key) for key, (name, _) in NUTRIENTS.items()})
        energy_id = next((key for key in ENERGY_IDS if key in values), None)
        row["energy_kcal"] = values[energy_id] if energy_id is not None else None
        row["energy_nutrient_id"] = energy_id
        missing = [name for name in REQUIRED if row[name] is None]
        if missing:
            excluded.append({"fdc_id": fdc_id, "missing": missing})
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No usable foods remain after validation")
    return (
        sorted(rows, key=lambda row: row["fdc_id"]),
        sorted(excluded, key=lambda row: row["fdc_id"]),
        sorted(adjusted, key=lambda row: row["fdc_id"]),
    )


def preprocess(archive: Path, config_path: Path, output: Path) -> dict:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if sha256(archive) != config["sha256"]:
        raise ValueError("Source checksum mismatch; preprocessing refused")
    with ZipFile(archive) as zipped:
        member = zipped.getinfo(config["member"])
        if member.file_size > 100 * 1024 * 1024:
            raise ValueError("Uncompressed dataset exceeds the 100 MiB limit")
        with zipped.open(member) as stream:
            foods = json.load(stream)["FoundationFoods"]
    rows, excluded, adjusted = clean_foods(foods)
    manifest = {
        "schema_version": 1,
        "preprocessing_version": "2",
        "source": config,
        "basis": "per 100 g edible portion",
        "energy_preference": list(ENERGY_IDS),
        "input_count": len(foods),
        "output_count": len(rows),
        "excluded": excluded,
        "adjusted_to_zero": adjusted,
        "missing_optional": {
            name: sum(row[name] is None for row in rows) for name in ("fiber_g", "sodium_mg")
        },
    }
    payload = json.dumps(
        {"manifest": manifest, "foods": rows}, indent=2, sort_keys=True, allow_nan=False
    ) + "\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_text(payload, encoding="utf-8", newline="\n")
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    LOGGER.info(
        "Kept %d/%d foods; excluded %d; set %d small negative carbohydrate values to 0",
        len(rows),
        len(foods),
        len(excluded),
        len(adjusted),
    )
    LOGGER.info("Missing optional nutrients: %s", manifest["missing_optional"])
    LOGGER.info("Dataset SHA-256: %s", sha256(output))
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/data.json"))
    parser.add_argument("--input", type=Path, default=Path("data/raw/foundation.zip"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/ingredients.json"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    preprocess(args.input, args.config, args.output)


if __name__ == "__main__":
    main()
