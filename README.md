# 🌕 Lunar Rover Navigation — Lite Edition

Runs locally on your **M1 Mac Air (8 GB RAM)** with zero Docker overhead.
Same codebase deploys to **GCP Cloud Run** with one command.

---

## What's different from the full version

| Feature | Full version | Lite (this project) |
|---------|-------------|---------------------|
| Database | PostgreSQL (Docker) | **SQLite** (file, zero setup) |
| Cache | Redis (Docker) | In-process (no Redis) |
| ML model | PyTorch U-Net | Heuristic (no PyTorch) |
| Startup | `docker-compose up` | `uvicorn app.main:app --reload` |
| RAM usage | ~2 GB | **~200 MB idle** |
| GCP deploy | Manual Dockerfile | **One command** (`./scripts/deploy_gcp.sh`) |

---

## Project structure

```
lunar_rover_lite/
├── app/
│   ├── main.py                  # FastAPI app factory
│   ├── api/
│   │   ├── schemas.py           # Pydantic request/response models
│   │   └── routes/
│   │       ├── missions.py      # All REST endpoints
│   │       └── websocket.py     # WS telemetry stream
│   ├── core/
│   │   ├── config.py            # Settings (SQLite local / Postgres GCP)
│   │   ├── exceptions.py        # Domain exceptions
│   │   └── logging.py           # Structlog
│   │── data/
│   │   ├── master_cost_map_v4.tif
│   │   └── Meet_001_hazards.json
│   │
│   ├── db/
│   │   ├── models.py            # SQLAlchemy ORM (dialect-agnostic)
│   │   └── session.py           # Async engine + WAL mode for SQLite
│   ├── geo/
│   │   ├── vrt_handler.py       # Pixel ↔ geo (cached)
│   │   └── patch_extractor.py   # JP2 elevation patch
│   │
│   ├── ml/
│   │   └── cost_map.py          # Heuristic cost map (PyTorch optional)
│   ├── planning/
│   │   ├── algorithms.py        # A* / Hybrid A* / RRT* + fallback
│   │   ├── dstar_lite.py        # D* Lite local replanning
│   │   └── path_converter.py    # Pixel↔latlon, RDP, smooth, interpolate
│   │
│   ├── services/
│   │   └── mission_service.py
│   │
│   ├── utils/
│   │   └── map_reader.py
│   │
│   ├── simulation/
│   │   └── traversal.py         # Rover traversal simulator
│   ├── lidar/
│   │   └── hazard_map.py        # LiDAR → boolean hazard mask
│   └── mission/
│       ├── service.py           # Pipeline orchestrator
│       ├── mineral_analysis.py  # H/Fe/Th mineral exposure
│       └── summary.py           # Mission summary builder
├── tests/
│   └── test_all.py              # Full test suite (no datasets needed)
├── scripts/
│   ├── setup_local.sh           # One-command M1 Mac setup
│   └── deploy_gcp.sh            # One-command GCP Cloud Run deploy
├── config/
│   └── .env.example
├── Dockerfile
└── requirements.txt
```

---

## Local setup (M1 Mac) — step by step

### Step 1 — Install Homebrew (if you don't have it)

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

### Step 2 — Run the setup script

```bash
chmod +x scripts/setup_local.sh
./scripts/setup_local.sh
```

This installs `gdal`, `geos`, `openjpeg`, and `python@3.11` via Homebrew,
creates a `.venv` virtual environment, installs all Python packages,
and copies `.env.example` → `.env`.

### Step 3 — Point .env at your external SSD

Open `.env` and update the dataset paths to wherever your SSD mounts on macOS.
macOS mounts external drives under `/Volumes/<drive-name>/`:

```env
# Find your SSD name: ls /Volumes/
SLDEM_JP2_PATH=/Volumes/LunarData/SLDEM2015_512_60S_60N_000_360.JP2
CRATER_CSV_PATH=/Volumes/LunarData/lunar_crater_database_robbins_2018.csv
HYDROGEN_DAT=/Volumes/LunarData/hydrogenhd.dat
IRON_DAT=/Volumes/LunarData/ironhd.dat
THORIUM_DAT=/Volumes/LunarData/thoriumhd.dat
DEFAULT_VRT_PATH=/Volumes/LunarData/lunar_image.vrt
```

> **Note:** The API starts and serves requests even without these files.
> Missions that need the JP2 dataset will fail gracefully with a clear
> error message. You can create and query missions without them.

### Step 4 — Start the API

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

Open in browser: **http://localhost:8000/docs**

The SQLite database (`lunar_rover.db`) is created automatically on first run.

---

## API quick reference

### Create a mission (lat/lon mode)

```bash
curl -X POST http://localhost:8000/mission/create \
  -H "Content-Type: application/json" \
  -d '{
    "start": {"lat": -10.0, "lon": 20.0},
    "goal":  {"lat": -5.0,  "lon": 30.0}
  }'
```

Response (`202 Accepted`):
```json
{
  "mission_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending",
  "input_mode": "latlon",
  "start_lat": -10.0, "start_lon": 20.0,
  "goal_lat": -5.0,   "goal_lon": 30.0,
  "message": "Mission created. Processing started in background."
}
```

### Create a mission (image pixel mode)

```bash
curl -X POST http://localhost:8000/mission/create \
  -H "Content-Type: application/json" \
  -d '{
    "start_pixel": {"x": 256, "y": 128},
    "goal_pixel":  {"x": 512, "y": 384},
    "vrt_file":    "/Volumes/LunarData/lunar_image.vrt"
  }'
```

### Poll status

```bash
curl http://localhost:8000/mission/<mission_id>/status
```

### Get summary (after completion)

```bash
curl http://localhost:8000/mission/<mission_id>/summary
```

```json
{
  "mission_id": "...",
  "summary": {
    "total_distance_m": 12450.5,
    "total_energy": 8923.2,
    "avg_risk_score": 0.23,
    "max_slope_deg": 18.4,
    "n_waypoints": 842,
    "hydrogen_mean": 0.000125,
    "hydrogen_exposure_pct": 34.5,
    "iron_mean": 8.42,
    "iron_exposure_pct": 60.2,
    "thorium_mean": 1.1,
    "thorium_exposure_pct": 20.0,
    "algorithm_used": "astar",
    "replanning_triggered": false
  },
  "global_path_latlon": [[-10.0, 20.0], ..., [-5.0, 30.0]]
}
```

### Export path as GeoJSON

```bash
curl http://localhost:8000/mission/<mission_id>/path
```

### Push LiDAR obstacles → D* Lite replan

```bash
curl -X POST http://localhost:8000/mission/<mission_id>/lidar \
  -H "Content-Type: application/json" \
  -d '{
    "mission_id": "<mission_id>",
    "current_step": 42,
    "obstacles": [
      {"x": 120, "y": 340, "radius": 5},
      {"x": 200, "y": 100, "radius": 3}
    ]
  }'
```

### WebSocket telemetry

```javascript
const ws = new WebSocket("ws://localhost:8000/ws/mission/<mission_id>/telemetry");
ws.onmessage = (e) => {
  const msg = JSON.parse(e.data);
  if (msg.type === "telemetry") {
    console.log(msg.payload.step, msg.payload.lat, msg.payload.lon);
  }
  if (msg.type === "complete") {
    console.log("Done!", msg.payload.summary);
  }
};
```

### List all missions

```bash
curl "http://localhost:8000/mission?limit=10&offset=0"
```

### Delete a mission

```bash
curl -X DELETE http://localhost:8000/mission/<mission_id>
```

---

## Run the tests

No dataset files or external services needed:

```bash
source .venv/bin/activate
pip install pytest
pytest tests/ -v
```

Expected output:
```
tests/test_all.py::TestCostMap::test_flat_patch_zero_cost   PASSED
tests/test_all.py::TestCostMap::test_normalised             PASSED
tests/test_all.py::TestCostMap::test_shape_preserved        PASSED
tests/test_all.py::TestAStar::test_fallback_returns_name    PASSED
tests/test_all.py::TestAStar::test_in_bounds                PASSED
tests/test_all.py::TestAStar::test_reaches_goal             PASSED
...  (28 tests total)
```

---

## GCP Cloud Run deploy

### Prerequisites

```bash
# Install Google Cloud CLI (M1 native arm64 binary)
brew install --cask google-cloud-sdk

# Authenticate
gcloud auth login
gcloud config set project YOUR_PROJECT_ID

# Enable Docker auth for gcr.io
gcloud auth configure-docker
```

### One-command deploy

1. Add your GCP project ID to `.env`:

```env
GCP_PROJECT_ID=your-actual-project-id
GCP_REGION=us-central1
GCP_SERVICE_NAME=lunar-rover-api
```

2. Run:

```bash
chmod +x scripts/deploy_gcp.sh
./scripts/deploy_gcp.sh
```

The script:
- Enables Cloud Run + Artifact Registry APIs
- Builds your Docker image via Cloud Build (builds on GCP, not your Mac)
- Deploys to Cloud Run with **scale-to-zero** (costs $0 when idle)
- Prints the live API URL

### Database on GCP

**Option A — SQLite in /tmp (simplest, free, ephemeral)**

This is the default. Data is lost when the Cloud Run instance restarts.
Fine for demos and testing.

**Option B — Cloud SQL Postgres (production)**

```bash
# Create a Cloud SQL Postgres instance (cheapest tier: ~$7/month)
gcloud sql instances create lunar-rover-db \
  --database-version=POSTGRES_15 \
  --tier=db-f1-micro \
  --region=us-central1

# Create database and user
gcloud sql databases create lunar_rover --instance=lunar-rover-db
gcloud sql users create rover \
  --instance=lunar-rover-db \
  --password=CHOOSE_A_PASSWORD

# Add to .env
DATABASE_URL=postgresql+asyncpg://rover:CHOOSE_A_PASSWORD@/lunar_rover?host=/cloudsql/PROJECT_ID:us-central1:lunar-rover-db
```

Then redeploy — the deploy script picks up the new `DATABASE_URL` automatically.

### Datasets on GCP

Upload your SSD datasets to a GCS bucket:

```bash
# Create bucket (in same region as Cloud Run)
gcloud storage buckets create gs://your-lunar-data-bucket \
  --location=us-central1

# Upload datasets from your SSD
gcloud storage cp /Volumes/LunarData/*.JP2 gs://your-lunar-data-bucket/
gcloud storage cp /Volumes/LunarData/*.csv gs://your-lunar-data-bucket/
gcloud storage cp /Volumes/LunarData/*.dat gs://your-lunar-data-bucket/
gcloud storage cp /Volumes/LunarData/*.vrt gs://your-lunar-data-bucket/

# Add bucket name to .env
GCP_DATA_BUCKET=your-lunar-data-bucket
```

Redeploy and your Cloud Run container will find the datasets.

---

## Memory usage on M1 (8 GB)

| Component | RAM |
|-----------|-----|
| Uvicorn workers | ~80 MB |
| SQLite (WAL mode) | ~5 MB |
| NumPy (per request, varies with patch size) | ~100–400 MB peak |
| Python overhead | ~60 MB |
| **Total idle** | **~150 MB** |
| **Peak during planning** | **~600 MB** |

You have plenty of headroom. The API won't swap even while processing
a large JP2 patch alongside other apps.

---

## Environment variables reference

| Variable | Local default | GCP value |
|----------|--------------|-----------|
| `DATABASE_URL` | `sqlite+aiosqlite:///./lunar_rover.db` | `postgresql+asyncpg://...` |
| `SLDEM_JP2_PATH` | `/Volumes/LunarData/...JP2` | `/data/...JP2` (GCS mount) |
| `APP_ENV` | `development` | `production` |
| `LOG_LEVEL` | `INFO` | `INFO` |
| `MAX_RRT_ITERATIONS` | `3000` | `3000` |
| `GCP_PROJECT_ID` | _(empty)_ | `your-project-id` |
| `GCP_REGION` | `us-central1` | `us-central1` |

---

## Troubleshooting

**`rasterio` install fails on M1**

```bash
export GDAL_CONFIG=$(brew --prefix gdal)/bin/gdal-config
pip install rasterio --no-binary rasterio
```

**`ModuleNotFoundError: No module named 'app'`**

Make sure you're running from the project root:
```bash
cd lunar_rover_lite
uvicorn app.main:app --reload
```

**SSD not mounting**

```bash
ls /Volumes/   # see all mounted volumes
diskutil list  # see all disks
```

**GCP build fails**

```bash
# Check Cloud Build logs
gcloud builds list --limit=5
gcloud builds log <BUILD_ID>
```

**Cloud Run cold start is slow**

Set `--min-instances 1` in `deploy_gcp.sh` to keep one instance warm.
Note: this costs ~$5/month for the smallest instance.


