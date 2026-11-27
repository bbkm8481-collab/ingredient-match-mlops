from pydantic import BaseModel, ConfigDict, Field, field_validator

from ingredient_match.modeling.recommender import MAX_QUERY_LENGTH, Food


class SimilarRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ingredient: str = Field(min_length=1, max_length=MAX_QUERY_LENGTH)
    top_k: int = Field(default=5, ge=1, le=10, strict=True)

    @field_validator("ingredient")
    @classmethod
    def strip_ingredient(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Ingredient cannot be blank")
        return value


class NutrientComparison(BaseModel):
    source: float | None
    candidate: float | None
    delta: float | None


class Match(BaseModel):
    food: Food
    similarity: float
    comparison: dict[str, NutrientComparison]
    feature_contributions: dict[str, float]


class SimilarResponse(BaseModel):
    query: str
    matched_food: Food
    name_match_score: float
    matches: list[Match]
    basis: str
    model_version: str


class HealthResponse(BaseModel):
    status: str
    model_version: str
    food_count: int
    git_commit: str
