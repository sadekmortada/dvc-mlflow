# MLflow + FastAPI Digits Classifier

This repository follows the professor's MLflow example and completes the serving assignment:

1. Load a simple dataset and train two Random Forest models in Jupyter.
2. Track both runs in a remote MLflow Tracking Server.
3. Register the better model in the MLflow Model Registry and assign it the `champion` alias.
4. Build a Docker image that downloads the current `champion` model from MLflow during the image build.
5. Serve predictions through one FastAPI endpoint: `POST /predict`.
6. Use GitHub Actions to build the image and publish it to GitHub Container Registry (GHCR).

## 1. Project layout

```text
.
├── .github/workflows/build-image.yml
├── app/main.py
├── mlflow-server/
│   ├── Dockerfile
│   └── entrypoint.py
├── notebooks/MLFlowSetup.ipynb
├── scripts/fetch_model.py
├── Dockerfile
├── requirements-api.txt
├── requirements-server.txt
├── requirements-training.txt
└── README.md
```

## 2. Model and API contract

The notebook intentionally uses the same simple example as the supplied `MLFlowSetup.ipynb`:

- Dataset: `sklearn.datasets.load_digits()` (no separate dataset download is required).
- Each digit image is 8 × 8 pixels and becomes 64 numerical features after flattening.
- Split: 80% training and 20% testing, with `random_state=42`.
- Model 1: `RandomForestClassifier(n_estimators=20, max_depth=5, random_state=42)`.
- Model 2: `RandomForestClassifier(n_estimators=100, max_depth=10, random_state=42)`.
- Selection: the model with the higher test accuracy is registered as `DigitsRandomForest` and receives the MLflow alias `champion`.

The API accepts a JSON object containing one or more 64-value rows:

```json
{
  "instances": [
    [0, 0, 0, 7, 12, 0, 0, 0, 0, 0, 4, 16, 8, 0, 0, 0, 0, 0, 12, 11, 0, 0, 0, 0, 0, 0, 15, 10, 8, 6, 1, 0, 0, 0, 15, 16, 8, 10, 8, 0, 0, 0, 14, 7, 0, 0, 12, 0, 0, 0, 8, 11, 0, 5, 16, 2, 0, 0, 0, 9, 14, 14, 5, 0]
  ]
}
```

Response:

```json
{"predictions": [6]}
```

Every row must contain exactly 64 values. Invalid input receives HTTP 422.

## 3. DagsHub alternative used here

DagsHub is replaced by a self-hosted MLflow Tracking Server and two backing services:

| Component | Service | Purpose |
|---|---|---|
| MLflow Tracking Server and UI | Render | MLflow REST API, experiment UI, and Model Registry |
| Backend metadata store | Neon PostgreSQL | Runs, parameters, metrics, experiment and model registry metadata; also stores MLflow basic-auth users |
| Artifact store | Cloudflare R2 | Model files and run artifacts, accessed through MLflow's S3-compatible artifact support |

MLflow itself is not replaced. The server uses artifact proxying, so the notebook and Docker build authenticate to MLflow; they do not need Cloudflare R2 credentials. Only the MLflow server needs R2 credentials.

**Free-tier note:** Render Free web services can spin down after inactivity, and their local filesystem is ephemeral. That is why this setup stores metadata in Neon and artifacts in R2 rather than on the Render filesystem. The first request after an idle period can take time while Render wakes the server. Check current provider limits and pricing before deployment.

## 4. Create the remote storage services

### 4.1 Create a Neon PostgreSQL database

1. Create a project in [Neon](https://neon.tech/).
2. Create or use its default database.
3. Copy the **direct** PostgreSQL connection string (not the pooled/PgBouncer connection string for this first setup).
4. Keep the `sslmode=require` parameter if Neon provides it. The connection string should look similar to:

   ```text
   postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
   ```

5. Keep the URL private. You will add it to Render as `DATABASE_URL`.

### 4.2 Create a Cloudflare R2 bucket

1. Open [Cloudflare Dashboard](https://dash.cloudflare.com/) and go to **R2 Object Storage**.
2. Create a bucket, for example `digits-mlflow-artifacts`.
3. Under R2 API Tokens, create an S3 API token with **Object Read & Write** access to this bucket only.
4. Save the Access Key ID and Secret Access Key; Cloudflare does not show the secret again.
5. Copy the S3 API endpoint shown in R2, in this form:

   ```text
   https://ACCOUNT_ID.r2.cloudflarestorage.com
   ```

You will add these values to Render. Do not add R2 keys to the notebook or GitHub repository.

## 5. Publish this project to a public GitHub repository

1. Extract the ZIP archive.
2. On GitHub, create a new **public** repository. Do not initialize it with a README, license, or `.gitignore` because those files are already included.
3. From the extracted project folder, run:

   ```bash
   git init
   git add .
   git commit -m "Add MLflow FastAPI model serving project"
   git branch -M main
   git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
   git push -u origin main
   ```

Replace the remote URL with your own public repository URL.

## 6. Deploy the MLflow Tracking Server on Render

1. Sign in to [Render](https://render.com/) and choose **New → Web Service**.
2. Connect the public GitHub repository you just created.
3. Configure the service:
   - **Runtime:** Docker
   - **Root Directory:** leave blank (repository root)
   - **Dockerfile Path:** `mlflow-server/Dockerfile`
   - **Docker Build Context Directory:** `.` (repository root)
   - **Instance type:** Free is acceptable for a coursework demo, subject to its current limits.
4. Add the following environment variables in Render. Use the exact names:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | Direct Neon PostgreSQL URL from section 4.1 |
   | `R2_BUCKET` | Your R2 bucket name, e.g. `digits-mlflow-artifacts` |
   | `AWS_ACCESS_KEY_ID` | R2 Access Key ID |
   | `AWS_SECRET_ACCESS_KEY` | R2 Secret Access Key |
   | `MLFLOW_S3_ENDPOINT_URL` | `https://ACCOUNT_ID.r2.cloudflarestorage.com` |
   | `AWS_DEFAULT_REGION` | `auto` |
   | `MLFLOW_AUTH_ADMIN_USERNAME` | `admin` |
   | `MLFLOW_AUTH_ADMIN_PASSWORD` | A strong password of at least 12 characters |
   | `MLFLOW_FLASK_SERVER_SECRET_KEY` | A separate long random secret for Flask CSRF protection |
   | `MLFLOW_ALLOWED_HOSTS` | Your Render hostname, e.g. `your-service.onrender.com` (hostname only, no `https://`) |

5. Deploy the service. Save its public HTTPS URL, for example:

   ```text
   https://your-service.onrender.com
   ```

6. Open that URL in your browser. MLflow's login page should appear. Sign in with the admin username and password from Render.

The server startup script writes an authentication configuration using `DATABASE_URL`, so the MLflow login database is also durable in Neon. The MLflow server proxies artifact uploads/downloads to R2.

If Render reports a host-header/allowed-host error, verify that `MLFLOW_ALLOWED_HOSTS` is the exact `onrender.com` hostname assigned to the service, then redeploy.

## 7. Run the Jupyter notebook and register the model

Run this on your computer, not inside the Render service:

1. Install Python 3.11 (recommended for consistency with the Docker images).
2. Open a terminal in the extracted project directory.
3. Create and activate a virtual environment:

   **Windows PowerShell**

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   **macOS/Linux**

   ```bash
   python3.11 -m venv .venv
   source .venv/bin/activate
   ```

4. Install the notebook dependencies and Jupyter:

   ```bash
   python -m pip install --upgrade pip
   pip install -r requirements-training.txt notebook
   ```

5. Launch the notebook:

   ```bash
   jupyter notebook notebooks/MLFlowSetup.ipynb
   ```

6. Run the cells from top to bottom. In the remote connection cell, enter the Render HTTPS URL, username (usually `admin`), and password.
7. The notebook trains the two Random Forest configurations, logs both runs, compares accuracy, registers the better model, and sets `DigitsRandomForest@champion`.
8. Open the MLflow UI and confirm the experiment, two runs, parameters, accuracy metrics, registered model, and `champion` alias.

The model name and alias are case-sensitive. Keep `MODEL_NAME = "DigitsRandomForest"` in the notebook consistent with the Docker workflow.

## 8. Configure GitHub Actions secrets and variables

In your GitHub repository, open **Settings → Secrets and variables → Actions**.

Create one repository **variable**:

| Name | Value |
|---|---|
| `MLFLOW_TRACKING_URI` | The Render HTTPS URL, e.g. `https://your-service.onrender.com` |

Create these repository **secrets**:

| Name | Value |
|---|---|
| `MLFLOW_TRACKING_USERNAME` | MLflow username, usually `admin` |
| `MLFLOW_TRACKING_PASSWORD` | The corresponding MLflow password |

These secrets are mounted only during the Docker build to authenticate the model download. They are not copied into the final image.

## 9. Build and publish the FastAPI Docker image

The included workflow runs on every push to `main` and can also be started manually:

1. Ensure that the notebook has completed and that `DigitsRandomForest` has a `champion` alias.
2. Push the project to `main` (or open **Actions → Build and publish FastAPI image → Run workflow**).
3. Open the workflow run and confirm that **Build and push image** succeeds.
4. The image is published to GitHub Container Registry with `latest` and commit-SHA tags.
5. Open the repository's **Packages** section. GHCR packages may initially be private. Open the package settings and change visibility to **Public** if public image access is desired.

The Dockerfile does the following during the build:

- Installs the same MLflow and scikit-learn versions used by the notebook.
- Authenticates to the remote MLflow server using BuildKit-mounted secrets.
- Downloads `models:/DigitsRandomForest@champion` into the image.
- Loads the downloaded model and performs a small smoke-test prediction.
- Copies the model into the final image and starts FastAPI.

The final container does not contain the MLflow server password or require a connection to MLflow at runtime. It serves the model version that was current when that image was built.

## 10. Run and test the published image

Pull the image (replace owner and repository with your lowercase GitHub owner/repository names):

```bash
docker pull ghcr.io/YOUR_USERNAME/YOUR_REPOSITORY:latest
```

Run it:

```bash
docker run --rm -p 8000:8000 ghcr.io/YOUR_USERNAME/YOUR_REPOSITORY:latest
```

In another terminal, send the sample 8 × 8 digit from the notebook's test split:

```bash
curl -X POST "http://localhost:8000/predict" \
  -H "Content-Type: application/json" \
  -d '{"instances":[[0,0,0,7,12,0,0,0,0,0,4,16,8,0,0,0,0,0,12,11,0,0,0,0,0,0,15,10,8,6,1,0,0,0,15,16,8,10,8,0,0,0,14,7,0,0,12,0,0,0,8,11,0,5,16,2,0,0,0,9,14,14,5,0]]}'
```

The sample's expected label is `6`. The model's prediction should generally be `6`, though a model can occasionally misclassify an example. You can also copy the JSON generated by the final notebook cell into your request.

There is only one application API route: `POST /predict`. The Swagger and ReDoc pages are disabled.

## 11. Updating the model later

When you rerun the notebook, it creates new MLflow runs and registers another version of `DigitsRandomForest`. The notebook moves the `champion` alias to the newly selected best model. Re-run the GitHub Actions workflow to build a new image containing that version.

The already-built Docker image does not update itself; a new image build is required to fetch a newer model.

## Troubleshooting

- **MLflow login/401 error:** check the username/password and confirm the environment variables were entered correctly in the notebook or GitHub Actions.
- **MLflow 403 error:** use the MLflow admin account for this coursework setup; a newly created non-admin account may need explicit edit permissions.
- **No model/alias found during Docker build:** run all notebook cells through model registration and confirm that the `champion` alias exists.
- **R2 artifact error:** verify bucket name, S3 API endpoint, Access Key ID, Secret Access Key, and Object Read & Write permissions.
- **Neon database error:** verify the direct connection string, database name/password, and `sslmode=require` parameter.
- **Render service is waking up:** a free service may sleep when idle. Retry after the service has finished starting.
- **Docker image build fails while fetching the model:** verify the GitHub variable `MLFLOW_TRACKING_URI`, both GitHub secrets, and that the Render MLflow service is reachable.

## References

- [MLflow Tracking Server](https://mlflow.org/docs/latest/tracking/server/)
- [MLflow Model Registry](https://mlflow.org/docs/latest/model-registry/)
- [MLflow Basic HTTP Authentication](https://mlflow.org/docs/latest/self-hosting/security/basic-http-auth/)
- [Cloudflare R2 S3 API](https://developers.cloudflare.com/r2/get-started/s3/)
- [Render Web Services](https://render.com/docs/web-services)
