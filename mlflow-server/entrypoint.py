"""Start a secured MLflow server backed by Neon PostgreSQL and Cloudflare R2."""

import configparser
import os
from pathlib import Path


def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def main() -> None:
    database_url = required("DATABASE_URL")
    bucket = required("R2_BUCKET")
    required("AWS_ACCESS_KEY_ID")
    required("AWS_SECRET_ACCESS_KEY")
    required("MLFLOW_S3_ENDPOINT_URL")
    required("MLFLOW_AUTH_ADMIN_PASSWORD")
    required("MLFLOW_FLASK_SERVER_SECRET_KEY")

    os.environ.setdefault("AWS_DEFAULT_REGION", "auto")

    # Store MLflow login data in the same durable PostgreSQL database.
    # MLflow uses a separate auth migration table for its authentication schema.
    config = configparser.ConfigParser(interpolation=None)
    config["mlflow"] = {
        "database_uri": database_url,
        "default_permission": "READ",
    }
    auth_config_path = Path("/tmp/mlflow-basic-auth.ini")
    with auth_config_path.open("w", encoding="utf-8") as config_file:
        config.write(config_file)
    os.chmod(auth_config_path, 0o600)
    os.environ["MLFLOW_AUTH_CONFIG_PATH"] = str(auth_config_path)

    port = os.getenv("PORT", "5000")
    allowed_hosts = os.getenv("MLFLOW_ALLOWED_HOSTS", "*")
    artifact_destination = f"s3://{bucket}/mlflow-artifacts"

    command = [
        "mlflow",
        "server",
        "--host", "0.0.0.0",
        "--port", port,
        "--workers", "1",
        "--gunicorn-opts=--timeout 120",
        "--backend-store-uri", database_url,
        "--artifacts-destination", artifact_destination,
        "--app-name", "basic-auth",
        "--allowed-hosts", allowed_hosts,
    ]

    print("Starting authenticated MLflow Tracking Server.", flush=True)
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
