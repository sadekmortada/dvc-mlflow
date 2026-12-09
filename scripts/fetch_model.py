"""Download the registered MLflow model version assigned to the champion alias."""

import argparse
import shutil
import tempfile
from pathlib import Path

import mlflow
import mlflow.pyfunc
import numpy as np


def find_model_directory(downloaded_path: Path) -> Path:
    """Find the directory containing the MLflow MLmodel file."""
    if (downloaded_path / "MLmodel").is_file():
        return downloaded_path

    candidates = list(downloaded_path.rglob("MLmodel"))
    if len(candidates) == 1:
        return candidates[0].parent
    raise RuntimeError(
        f"Could not find exactly one MLmodel file under downloaded path: {downloaded_path}"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-name", required=True)
    parser.add_argument("--destination", required=True)
    args = parser.parse_args()

    tracking_uri = mlflow.get_tracking_uri()
    if not tracking_uri or tracking_uri == "file:///root/mlruns":
        raise RuntimeError("MLFLOW_TRACKING_URI must point to the remote MLflow server.")
    mlflow.set_registry_uri(tracking_uri)

    model_uri = f"models:/{args.model_name}@champion"
    destination = Path(args.destination).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)

    print(f"Downloading {model_uri} from {tracking_uri}")
    with tempfile.TemporaryDirectory(prefix="mlflow-model-") as temp_dir:
        downloaded = mlflow.artifacts.download_artifacts(
            artifact_uri=model_uri,
            dst_path=temp_dir,
        )
        source = find_model_directory(Path(downloaded))

        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(source, destination)

    # Confirm that the model can load from the copied, local directory.
    model = mlflow.pyfunc.load_model(str(destination))
    sample = np.zeros((1, 64), dtype=np.float64)
    prediction = model.predict(sample)
    print(f"Model copied to {destination}; smoke-test prediction: {int(prediction[0])}")


if __name__ == "__main__":
    main()
