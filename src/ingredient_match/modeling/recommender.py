import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import StandardScaler, normalize

FEATURES = ("protein_g", "fat_g", "carbohydrate_g")
COMPARISON = (*FEATURES, "energy_kcal", "fiber_g", "sodium_mg")
# Real USDA names reach 106 characters; leave room without accepting arbitrary payloads.
MAX_QUERY_LENGTH = 200


class Food(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    fdc_id: int = Field(gt=0)
    description: str = Field(min_length=1)
    protein_g: float = Field(ge=0)
    fat_g: float = Field(ge=0)
    carbohydrate_g: float = Field(ge=0)
    energy_kcal: float = Field(ge=0)
    fiber_g: float | None = Field(default=None, ge=0)
    sodium_mg: float | None = Field(default=None, ge=0)
    energy_nutrient_id: int


class ModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_name_score: float = Field(default=0.2, gt=0, le=1)
    features: tuple[str, ...] = FEATURES
    algorithm_version: str = "1"


class NoMatchError(ValueError):
    pass


class Recommender:
    def __init__(self, foods: list[Food], config: ModelConfig) -> None:
        if config.features != FEATURES or config.algorithm_version != "1":
            raise ValueError("Unsupported feature list or algorithm version")
        if len(foods) < 2 or len({food.fdc_id for food in foods}) != len(foods):
            raise ValueError("Training needs at least two foods with unique IDs")
        self.foods = sorted(foods, key=lambda food: food.fdc_id)
        self.config = config
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
        self.names = self.vectorizer.fit_transform([food.description for food in self.foods])
        self.scaler = StandardScaler(with_mean=False)
        raw = np.array([[getattr(food, key) for key in FEATURES] for food in self.foods])
        scaled = self.scaler.fit_transform(np.log1p(raw))
        self.vectors = normalize(scaled)
        self.usable = np.linalg.norm(self.vectors, axis=1) > 0
        if np.count_nonzero(self.usable) < 2:
            raise ValueError("At least two nonzero nutrient profiles are required")

    def lookup(self, query: str) -> tuple[int, float]:
        query = " ".join(query.split())
        if not query or len(query) > MAX_QUERY_LENGTH:
            raise ValueError(f"Ingredient must contain 1 to {MAX_QUERY_LENGTH} characters")
        scores = (self.names @ self.vectorizer.transform([query]).T).toarray().ravel()
        index = int(np.argmax(scores))
        score = float(scores[index])
        if score < self.config.min_name_score:
            raise NoMatchError("No confident name match; try a more specific ingredient")
        return index, score

    def similar(self, query: str, top_k: int) -> dict:
        if not 1 <= top_k <= 10:
            raise ValueError("top_k must be between 1 and 10")
        index, name_score = self.lookup(query)
        if not self.usable[index]:
            raise ValueError("Matched food has no comparable macronutrients")
        source = self.foods[index]
        scores = self.vectors @ self.vectors[index]
        order = np.argsort(-scores, kind="stable")
        candidates = [int(i) for i in order if i != index and self.usable[i]][:top_k]
        matches = []
        for candidate in candidates:
            target = self.foods[candidate]
            comparison = {}
            for key in COMPARISON:
                original, alternative = getattr(source, key), getattr(target, key)
                comparison[key] = {
                    "source": original,
                    "candidate": alternative,
                    "delta": (
                        round(alternative - original, 4)
                        if original is not None and alternative is not None
                        else None
                    ),
                }
            matches.append({
                "food": target.model_dump(),
                "similarity": round(float(np.clip(scores[candidate], 0, 1)), 6),
                "comparison": comparison,
                "feature_contributions": {
                    key: round(float(self.vectors[index, j] * self.vectors[candidate, j]), 6)
                    for j, key in enumerate(FEATURES)
                },
            })
        return {
            "query": query,
            "matched_food": source.model_dump(),
            "name_match_score": round(name_score, 6),
            "matches": matches,
            "basis": "per 100 g edible portion",
        }
