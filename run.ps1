# RebirthProof Phase 1 launcher: builds the worker image and UI if missing, then serves on :8000.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
docker image inspect rebirthproof-worker:1 *> $null
if ($LASTEXITCODE -ne 0) { docker build -t rebirthproof-worker:1 worker }
docker image inspect rebirthproof-java-worker:1 *> $null
if ($LASTEXITCODE -ne 0) { docker build -t rebirthproof-java-worker:1 -f worker/Dockerfile.java worker }
if (-not (Test-Path frontend/dist/index.html)) {
  Push-Location frontend; npm install --no-fund --no-audit; npm run build; Pop-Location
}
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
