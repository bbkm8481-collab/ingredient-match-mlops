import pytest

from ingredient_match.modeling.recommender import Food, ModelConfig, Recommender


@pytest.fixture
def model() -> Recommender:
    # Synthetic values isolate retrieval behavior from changes to USDA downloads.
    rows = [
        (1, "Apple raw", 0.3, 0.2, 14, 52),
        (2, "Pear raw", 0.4, 0.1, 15, 57),
        (3, "Chicken breast", 31, 3.6, 0, 165),
        (4, "Water", 0, 0, 0, 0),
    ]
    return Recommender([
        Food(
            fdc_id=fdc_id, description=name, protein_g=protein, fat_g=fat,
            carbohydrate_g=carbs, energy_kcal=energy, energy_nutrient_id=1008,
        )
        for fdc_id, name, protein, fat, carbs, energy in rows
    ], ModelConfig())
