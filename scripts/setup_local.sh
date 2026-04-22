#!/usr/bin/env bash
# scripts/setup_local.sh
#
# One-command local setup for M1 Mac.
# Run once after cloning the repo.
#
# Usage:
#   chmod +x scripts/setup_local.sh
#   ./scripts/setup_local.sh

set -euo pipefail

echo ""
echo "==> Lunar Rover: Local Setup (M1 Mac)"
echo ""

# ── Check Homebrew ────────────────────────────────────────────────────────────
if ! command -v brew &>/dev/null; then
  echo "ERROR: Homebrew not found. Install from https://brew.sh first."
  exit 1
fi

# ── System deps (GDAL, GEOS, OpenJPEG for rasterio) ──────────────────────────
echo "==> Installing system deps via Homebrew..."
brew install gdal geos openjpeg python@3.11 || true

# ── Python virtual environment ────────────────────────────────────────────────
echo "==> Creating Python 3.11 virtual environment..."
python3.11 -m venv .venv
source .venv/bin/activate

# ── pip upgrade ───────────────────────────────────────────────────────────────
pip install --upgrade pip --quiet

# ── Install Python deps ───────────────────────────────────────────────────────
echo "==> Installing Python packages (ARM-native wheels)..."
# rasterio needs GDAL path hints on macOS
export GDAL_CONFIG="$(brew --prefix gdal)/bin/gdal-config"
export GEOS_CONFIG="$(brew --prefix geos)/bin/geos-config"

pip install -r requirements.txt

# ── Copy .env ─────────────────────────────────────────────────────────────────
if [ ! -f .env ]; then
  cp config/.env.example .env
  echo ""
  echo "==> Created .env from template."
  echo "    IMPORTANT: Edit .env and set your SSD dataset paths:"
  echo "    SLDEM_JP2_PATH=/Volumes/YourSSD/SLDEM2015_512_60S_60N_000_360.JP2"
  echo "    (and the other CRATER_CSV_PATH, HYDROGEN_DAT, IRON_DAT, THORIUM_DAT)"
fi

echo ""
echo "=========================================="
echo "  Setup complete!"
echo ""
echo "  To start the API:"
echo "    source .venv/bin/activate"
echo "    uvicorn app.main:app --reload"
echo ""
echo "  Then open: http://localhost:8000/docs"
echo "=========================================="
