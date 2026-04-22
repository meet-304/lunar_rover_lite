#!/usr/bin/env bash
# scripts/deploy_gcp.sh
#
# One-command GCP Cloud Run deploy.
#
# Prerequisites:
#   brew install --cask google-cloud-sdk
#   gcloud auth login
#   gcloud auth configure-docker
#
# Usage:
#   chmod +x scripts/deploy_gcp.sh
#   ./scripts/deploy_gcp.sh
#
# What it does:
#   1. Reads GCP_* vars from .env
#   2. Builds + pushes Docker image to Artifact Registry
#   3. Deploys to Cloud Run (scale-to-zero, free tier eligible)
#   4. Optionally sets DATABASE_URL for Cloud SQL

set -euo pipefail

# ── Load .env ────────────────────────────────────────────────────────────────
if [ -f .env ]; then
  set -a; source .env; set +a
fi

PROJECT="${GCP_PROJECT_ID:?Set GCP_PROJECT_ID in .env}"
REGION="${GCP_REGION:-us-central1}"
SERVICE="${GCP_SERVICE_NAME:-lunar-rover-api}"
BUCKET="${GCP_DATA_BUCKET:-}"

IMAGE="gcr.io/$PROJECT/$SERVICE:latest"

echo ""
echo "==> Lunar Rover: GCP Cloud Run Deploy"
echo "    Project : $PROJECT"
echo "    Region  : $REGION"
echo "    Service : $SERVICE"
echo "    Image   : $IMAGE"
echo ""

# ── Enable APIs (idempotent) ──────────────────────────────────────────────────
echo "==> Enabling GCP APIs..."
gcloud services enable \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  cloudbuild.googleapis.com \
  --project="$PROJECT" --quiet

# ── Build & push ──────────────────────────────────────────────────────────────
echo "==> Building Docker image (multi-arch for Cloud Run)..."
gcloud builds submit \
  --tag "$IMAGE" \
  --project "$PROJECT" \
  --quiet

# ── Compose env vars for Cloud Run ───────────────────────────────────────────
CLOUD_ENV="APP_ENV=production,LOG_LEVEL=INFO"

# Database: Cloud SQL (Postgres) if configured, else keep SQLite in /tmp
if [ -n "${DATABASE_URL:-}" ] && [[ "$DATABASE_URL" == *"postgresql"* ]]; then
  CLOUD_ENV="$CLOUD_ENV,DATABASE_URL=$DATABASE_URL"
  echo "    DB      : Cloud SQL (Postgres)"
else
  CLOUD_ENV="$CLOUD_ENV,DATABASE_URL=sqlite+aiosqlite:////tmp/lunar_rover.db"
  echo "    DB      : SQLite in /tmp (ephemeral — use Cloud SQL for production)"
fi

# Dataset paths: GCS bucket mounted via Cloud Storage FUSE, or /tmp after download
if [ -n "$BUCKET" ]; then
  DATA_PREFIX="gs://$BUCKET"
  CLOUD_ENV="$CLOUD_ENV,SLDEM_JP2_PATH=/data/SLDEM2015_512_60S_60N_000_360.JP2"
  CLOUD_ENV="$CLOUD_ENV,CRATER_CSV_PATH=/data/lunar_crater_database_robbins_2018.csv"
  CLOUD_ENV="$CLOUD_ENV,HYDROGEN_DAT=/data/hydrogenhd.dat"
  CLOUD_ENV="$CLOUD_ENV,IRON_DAT=/data/ironhd.dat"
  CLOUD_ENV="$CLOUD_ENV,THORIUM_DAT=/data/thoriumhd.dat"
fi

# ── Deploy ────────────────────────────────────────────────────────────────────
echo "==> Deploying to Cloud Run..."
gcloud run deploy "$SERVICE" \
  --image "$IMAGE" \
  --region "$REGION" \
  --project "$PROJECT" \
  --platform managed \
  --allow-unauthenticated \
  --memory 2Gi \
  --cpu 2 \
  --min-instances 0 \
  --max-instances 5 \
  --concurrency 80 \
  --timeout 300 \
  --set-env-vars "$CLOUD_ENV" \
  --quiet

# ── Print URL ─────────────────────────────────────────────────────────────────
URL=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format "value(status.url)")

echo ""
echo "=========================================="
echo "  Deploy complete!"
echo "  API URL : $URL"
echo "  Docs    : $URL/docs"
echo "  Health  : $URL/health"
echo "=========================================="
