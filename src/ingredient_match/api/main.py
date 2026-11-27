import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest

from ingredient_match.api.metrics import RequestMetrics
from ingredient_match.api.schemas import HealthResponse, SimilarRequest, SimilarResponse
from ingredient_match.modeling.artifacts import load_model
from ingredient_match.modeling.recommender import NoMatchError, Recommender

LOGGER = logging.getLogger(__name__)


def create_app(model: Recommender | None = None, model_version: str = "test") -> FastAPI:
    registry = CollectorRegistry()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        if model is None:
            loaded, metadata = load_model(Path(os.getenv("MODEL_DIR", "artifacts/model")))
            application.state.model = loaded
            application.state.model_version = metadata["model_version"]
        else:
            application.state.model = model
            application.state.model_version = model_version
        LOGGER.info("Model loaded: %s", application.state.model_version)
        yield

    application = FastAPI(title="IngredientMatch", version="0.1.0", lifespan=lifespan)
    application.add_middleware(RequestMetrics, registry=registry)

    @application.get("/health", response_model=HealthResponse)
    def health() -> dict:
        # Deployments compare git_commit with the expected SHA to prove the new image is serving.
        return {
            "status": "ok",
            "model_version": application.state.model_version,
            "food_count": len(application.state.model.foods),
            "git_commit": os.getenv("APP_GIT_COMMIT", "local"),
        }

    @application.post("/similar", response_model=SimilarResponse)
    def similar(request: SimilarRequest) -> dict:
        try:
            result = application.state.model.similar(request.ingredient, request.top_k)
        except NoMatchError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {**result, "model_version": application.state.model_version}

    @application.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST})

    return application


app = create_app()
