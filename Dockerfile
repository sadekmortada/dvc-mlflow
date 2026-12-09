# syntax=docker/dockerfile:1.7

# Stage 1: connect to remote MLflow and download the current champion model.
FROM python:3.11-slim AS model-fetch
WORKDIR /build
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements-api.txt ./requirements-api.txt
RUN python -m pip install --no-cache-dir -r requirements-api.txt
COPY scripts/fetch_model.py ./fetch_model.py

ARG MLFLOW_TRACKING_URI
ARG MODEL_NAME=DigitsRandomForest

RUN --mount=type=secret,id=mlflow_username,required=true \
    --mount=type=secret,id=mlflow_password,required=true \
    set -eu; \
    test -n "$MLFLOW_TRACKING_URI"; \
    export MLFLOW_TRACKING_URI="$MLFLOW_TRACKING_URI"; \
    export MLFLOW_TRACKING_USERNAME="$(cat /run/secrets/mlflow_username)"; \
    export MLFLOW_TRACKING_PASSWORD="$(cat /run/secrets/mlflow_password)"; \
    python fetch_model.py --model-name "$MODEL_NAME" --destination /build/model

# Stage 2: build the small runtime image with the model copied inside it.
FROM python:3.11-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MODEL_PATH=/app/model

COPY requirements-api.txt ./requirements-api.txt
RUN python -m pip install --no-cache-dir -r requirements-api.txt \
    && rm requirements-api.txt

COPY app ./app
COPY --from=model-fetch /build/model ./model

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
