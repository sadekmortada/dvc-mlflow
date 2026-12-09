FROM python:3.11-slim
WORKDIR /srv/mlflow
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements-server.txt ./requirements-server.txt
RUN python -m pip install --no-cache-dir -r requirements-server.txt \
    && rm requirements-server.txt

COPY mlflow-server/entrypoint.py ./entrypoint.py
CMD ["python", "entrypoint.py"]
