"""Runtime configuration (env-overridable). No secrets are stored here."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("RP_DATA_DIR", ROOT / "data")).resolve()
SAMPLES_DIR = ROOT / "samples"
FRONTEND_DIST = ROOT / "frontend" / "dist"

MAX_UPLOAD_BYTES = int(os.environ.get("RP_MAX_UPLOAD_BYTES", 2 * 1024 * 1024))  # raw request file
MAX_FILE_BYTES = int(os.environ.get("RP_MAX_FILE_BYTES", 1024 * 1024))  # each extracted file
MAX_ZIP_TOTAL_BYTES = int(os.environ.get("RP_MAX_ZIP_TOTAL_BYTES", 20 * 1024 * 1024))
MAX_ZIP_ENTRIES = int(os.environ.get("RP_MAX_ZIP_ENTRIES", 500))
MAX_COMPRESSION_RATIO = 100
ALLOWED_EXTENSIONS = {".cbl", ".cob", ".cpy", ".py", ".java", ".json", ".txt", ".jcl", ".dat", ".md"}

WORKER_IMAGE = os.environ.get("RP_WORKER_IMAGE", "rebirthproof-worker:1")
JAVA_WORKER_IMAGE = os.environ.get("RP_JAVA_WORKER_IMAGE", "rebirthproof-java-worker:1")
CASE_TIMEOUT_S = 2.0
CASE_CPU_S = 2
CASE_MEMORY_MB = 128
CONTAINER_MEMORY = "512m"
CONTAINER_CPUS = "1"
CONTAINER_PIDS = 64
MAX_OUTPUT_BYTES = 64 * 1024
SHARD_CONTAINERS = int(os.environ.get("RP_SHARD_CONTAINERS", 4))  # concurrent per-case-JVM Java containers
SHARD_MIN_CASES = 50
MAX_CONCURRENT_JOBS = int(os.environ.get("RP_MAX_CONCURRENT_JOBS", 2))
MAX_CASES = 2000

BEDROCK_MODEL_ID = os.environ.get("RP_BEDROCK_MODEL_ID", "")  # empty => deterministic demo mode
BEDROCK_REGION = os.environ.get("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))
AI_PROMPT_VERSION = "rules-explain-v1"
AI_MAX_RETRIES = 3
# Restricted public-demo mode (see app/public.py and docs/DEPLOY.md). Off by default: local mode keeps full functionality.
PUBLIC_DEMO = os.environ.get("RP_PUBLIC_DEMO", "") == "1"
PUBLIC_RATE_PER_MIN = int(os.environ.get("RP_PUBLIC_RATE_PER_MIN", 30))  # write requests per visitor and per client address
PUBLIC_MAX_PROJECTS_PER_VISITOR = int(os.environ.get("RP_PUBLIC_MAX_PROJECTS_PER_VISITOR", 3))
PUBLIC_MAX_PROJECTS_TOTAL = int(os.environ.get("RP_PUBLIC_MAX_PROJECTS_TOTAL", 300))
PUBLIC_SECURE_COOKIE = os.environ.get("RP_PUBLIC_SECURE_COOKIE", "1") == "1"  # set 0 only for plain-http local testing
# Lazarus Intelligence (Phase 7): live Bedrock model for the investigation agents. Empty = disabled (deterministic product only).
LAZARUS_MODEL_ID = os.environ.get("RP_LAZARUS_MODEL_ID", "")
LAZARUS_FALLBACK_MODEL_ID = os.environ.get("RP_LAZARUS_FALLBACK_MODEL_ID", "")
LAZARUS_REGION = os.environ.get("RP_LAZARUS_REGION", os.environ.get("AWS_REGION", "ap-south-1"))
# On-demand prices per 1K tokens (USD), AWS Price List API, ap-south-1, retrieved 2026-12-02. Used only for cost estimates.
LAZARUS_PRICES = {"deepseek.v3.2": {"input": 0.00074, "output": 0.00222}}
