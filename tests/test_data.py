import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from ingredient_match.data.download import download, sha256
from ingredient_match.data.preprocess import clean_foods, preprocess

URL = "https://fdc.nal.usda.gov/test.zip"


def food(fdc_id: int = 1) -> dict:
    """Synthetic schema fixture, not real nutritional data."""
    return {
        "fdcId": fdc_id,
        "dataType": "Foundation",
        "description": " Example   food ",
        "foodNutrients": [
            {"nutrient": {"id": key, "unitName": unit}, "amount": amount}
            for key, unit, amount in (
                (1003, "g", 2),
                (1004, "g", 0),
                (1005, "g", 10),
                (2047, "kcal", 48),
                (1008, "kcal", 49),
            )
        ],
    }


def test_missing_is_not_zero_and_energy_preference() -> None:
    incomplete = food(2)
    incomplete["foodNutrients"] = incomplete["foodNutrients"][1:]
    rows, excluded, adjusted = clean_foods([incomplete, food()])
    assert rows[0]["description"] == "Example food"
    assert rows[0]["fat_g"] == 0
    assert rows[0]["fiber_g"] is None
    assert rows[0]["sodium_mg"] is None
    assert rows[0]["energy_kcal"] == 48
    assert rows[0]["energy_nutrient_id"] == 2047
    assert excluded == [{"fdc_id": 2, "missing": ["protein_g"]}]
    assert adjusted == []


def test_small_negative_carbohydrate_by_difference_becomes_zero_and_is_recorded() -> None:
    item = food()
    item["foodNutrients"][2]["amount"] = -0.475
    rows, _, adjusted = clean_foods([item])
    assert rows[0]["carbohydrate_g"] == 0
    assert adjusted == [{"fdc_id": 1, "nutrient_id": 1005, "original": -0.475}]
    item["foodNutrients"][2]["amount"] = -1.5
    with pytest.raises(ValueError, match="Invalid amount"):
        clean_foods([item])


@pytest.mark.parametrize("amount", [-1, float("nan"), float("inf"), "2", True])
def test_invalid_amount_rejected(amount: object) -> None:
    item = food()
    item["foodNutrients"][0]["amount"] = amount
    with pytest.raises(ValueError, match="Invalid amount"):
        clean_foods([item])


def test_wrong_units_duplicates_and_empty_dataset() -> None:
    item = food()
    item["foodNutrients"][0]["nutrient"]["unitName"] = "mg"
    with pytest.raises(ValueError, match="Unexpected unit"):
        clean_foods([item])
    with pytest.raises(ValueError, match="duplicate FDC"):
        clean_foods([food(), food()])
    with pytest.raises(ValueError, match="No usable"):
        clean_foods([])


def test_download_verification_and_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    content = b"downloaded bytes"
    expected = hashlib.sha256(content).hexdigest()
    calls = []

    def response(url: str, timeout: int) -> io.BytesIO:
        calls.append(url)
        return io.BytesIO(content)

    monkeypatch.setattr("ingredient_match.data.download.urlopen", response)
    target = tmp_path / "source.zip"
    download(URL, expected, target)
    download(URL, expected, target)
    assert calls == [URL]
    target.write_bytes(b"corrupt cache")
    with pytest.raises(ValueError, match="Cached checksum mismatch"):
        download(URL, expected, target)
    with pytest.raises(ValueError, match="Downloaded checksum mismatch"):
        download(URL, "0" * 64, tmp_path / "bad.zip")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["source.zip"]


def test_preprocessing_is_reproducible_and_checks_source(tmp_path: Path) -> None:
    archive = tmp_path / "source.zip"
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("foods.json", json.dumps({"FoundationFoods": [food(2), food(1)]}))
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "url": URL,
                "release": "test",
                "member": "foods.json",
                "sha256": sha256(archive),
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "ingredients.json"
    preprocess(archive, config, output)
    before = output.read_bytes()
    preprocess(archive, config, output)
    assert output.read_bytes() == before
    result = json.loads(before)
    assert [row["fdc_id"] for row in result["foods"]] == [1, 2]
    assert result["manifest"]["input_count"] == result["manifest"]["output_count"] == 2
    archive.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="Source checksum mismatch"):
        preprocess(archive, config, output)
    assert output.read_bytes() == before
