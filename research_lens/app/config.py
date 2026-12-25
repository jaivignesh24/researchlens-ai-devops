"""Central settings, read from environment variables."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

APP_NAME = os.environ.get("APP_NAME", "ResearchLens-AI")
APP_VERSION = os.environ.get("APP_VERSION", "1.1.0")
APP_ENV = os.environ.get("APP_ENV", "production")
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

# Optional LLM configuration (without a key the system runs in offline extractive mode)
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-1.5-flash")

# Embedding configuration: auto | sentence-transformers | hash
EMBED_MODEL = os.environ.get("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
EMBED_BACKEND = os.environ.get("EMBED_BACKEND", "auto").strip().lower()

# Pipeline thresholds (original defaults preserved)
CHUNK_WORDS = int(os.environ.get("CHUNK_WORDS", "180"))
CHUNK_OVERLAP = int(os.environ.get("CHUNK_OVERLAP", "30"))
SUPPORT_THRESHOLD = float(os.environ.get("SUPPORT_THRESHOLD", "0.35"))
GAP_CLUSTER_SIM = float(os.environ.get("GAP_CLUSTER_SIM", "0.45"))

# Persistence paths (configurable for Docker volumes and Kubernetes PVCs)
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
REPORT_DIR = os.environ.get("REPORT_DIR", os.path.join(BASE_DIR, "reports"))
DB_PATH = os.environ.get("DB_PATH", os.path.join(DATA_DIR, "research_lens.db"))

# API upload & networking guardrails
MAX_UPLOAD_FILES = int(os.environ.get("MAX_UPLOAD_FILES", "10"))
MAX_FILE_SIZE_MB = int(os.environ.get("MAX_FILE_SIZE_MB", "25"))
LLM_TIMEOUT_SECONDS = int(os.environ.get("LLM_TIMEOUT_SECONDS", "30"))
CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
ENABLE_METRICS = os.environ.get("ENABLE_METRICS", "true").strip().lower() in ("1", "true", "yes")
