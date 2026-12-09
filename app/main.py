import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import mlflow.pyfunc
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

MODEL_PATH = Path(os.getenv("MODEL_PATH", "/app/model"))
EXPECTED_FEATURES = 64  # load_digits() images are 8 x 8 pixels, flattened.


class PredictRequest(BaseModel):
    """A batch of flattened 8x8 digit images (64 values per image)."""

    instances: list[list[float]] = Field(min_length=1)

    @field_validator("instances")
    @classmethod
    def validate_instances(cls, instances: list[list[float]]) -> list[list[float]]:
        for index, row in enumerate(instances):
            if len(row) != EXPECTED_FEATURES:
                raise ValueError(
                    f"instances[{index}] must contain exactly {EXPECTED_FEATURES} values; "
                    f"received {len(row)}."
                )
        return instances


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not MODEL_PATH.exists():
        raise RuntimeError(
            f"Model directory not found: {MODEL_PATH}. Build the image after registering "
            "a model and assigning the 'champion' alias in MLflow."
        )
    app.state.model = mlflow.pyfunc.load_model(str(MODEL_PATH))
    yield


app = FastAPI(
    title="Digits Classifier API",
    description="Predicts handwritten digits using the champion MLflow Random Forest model.",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)


@app.post("/predict")
async def predict(payload: PredictRequest, request: Request) -> dict[str, Any]:
    """Predict digit labels for one or more 8x8 images flattened to 64 values."""
    try:
        features = np.asarray(payload.instances, dtype=np.float64)
        predictions = request.app.state.model.predict(features)
        return {"predictions": [int(value) for value in predictions]}
    except Exception as exc:  # Keep inference errors as a clean API response.
        raise HTTPException(status_code=500, detail="Model prediction failed.") from exc
