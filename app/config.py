import os

EXTRACTOR_URL = os.getenv("EXTRACTOR_URL", "http://localhost:8001")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gemma4")
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0"))
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "300"))
LLM_MAX_CHARS = int(os.getenv("LLM_MAX_CHARS", "60000"))
# "true": sendet response_format={"type":"json_object"} (vLLM, Ollama, LM Studio unterstützen das)
LLM_JSON_MODE = os.getenv("LLM_JSON_MODE", "true").lower() == "true"
# Zertifikat des KI-Servers prüfen (false nur bei selbstsignierten Zertifikaten im eigenen Netz).
# LLM_VERIFY_SSL ist der frühere Name und gilt weiter: "false" in einem der beiden schaltet die Prüfung ab.
LLM_VERIFY_TLS = all(os.getenv(name, "true").strip().lower() != "false" for name in ("LLM_VERIFY_TLS", "LLM_VERIFY_SSL"))
DATA_DIR = os.getenv("DATA_DIR", "./data")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "50"))

# Langfuse-Tracing (optional; aktiv, sobald Public und Secret Key gesetzt sind)
LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")
LANGFUSE_BASE_URL = os.getenv("LANGFUSE_BASE_URL", os.getenv("LANGFUSE_HOST", "http://localhost:3000"))
LANGFUSE_ENVIRONMENT = os.getenv("LANGFUSE_ENVIRONMENT", "default")
# false: Dokumenttext, Prompts und Antworten werden nicht an Langfuse übertragen, nur Metadaten (Dauer, Tokens, Status)
LANGFUSE_LOG_CONTENT = os.getenv("LANGFUSE_LOG_CONTENT", "true").lower() == "true"
TRACING_ENABLED = bool(LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY)
