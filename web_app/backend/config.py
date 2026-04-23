import os

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# LM Studio local server: the single source of truth for all LLM and embedding calls
# (chat, policy gap analysis, Egyptian legal analysis, and the policy-chat RAG index).
LM_STUDIO_BASE_URL = os.getenv("LM_STUDIO_BASE_URL", "http://127.0.0.1:1234")
# Primary local model for gap analysis (LM Studio model name / slug).
LM_STUDIO_MODEL = os.getenv("LM_STUDIO_MODEL", "lama 3.1 8b trained on dataset v4")
# Second local model for optional dual validation pass (same LM Studio server; load this model or use a second instance).
LM_STUDIO_GAP_VALIDATION_MODEL = os.getenv(
    "LM_STUDIO_GAP_VALIDATION_MODEL",
    "foundation sec 8b trained on dataset v4",
)


# Optional positive float.
def _optional_positive_float(env_name: str, default: str) -> float | None:
    """
    >0 = use that value. Set env to 0, false, or off to disable (return None).
    Reduces stutter in small models when we forward to LM Studio as repeat_penalty.
    """
    raw = (os.getenv(env_name, default) or "").strip().lower()
    if raw in ("", "0", "false", "no", "off"):
        return None
    try:
        v = float(raw)
        return v if v > 0 else None
    except ValueError:
        return None


# Policy gap / validation LM calls only (local /api/v1/chat). Set POLICY_GAP_LM_REPEAT_PENALTY=0 to disable.
POLICY_GAP_LM_REPEAT_PENALTY = _optional_positive_float("POLICY_GAP_LM_REPEAT_PENALTY", "1.1")

# When true (default), Policy Gap Analyzer may run a second local pass unless the client disables it. Ignored for GRC/online route.
POLICY_GAP_DUAL_VALIDATION_ENABLED = os.getenv("POLICY_GAP_DUAL_VALIDATION_ENABLED", "1").lower() in (
    "1",
    "true",
    "yes",
)
# Embedding model used by the policy chatbot's vector RAG (LM Studio OpenAI-compat /v1/embeddings).
# Policy gap analysis and Egyptian-legal analysis send the full extracted document directly and do
# NOT use embeddings/RAG. Load an embed model in LM Studio for the chatbot's RAG to work.
LM_STUDIO_EMBEDDING_MODEL = os.getenv("LM_STUDIO_EMBEDDING_MODEL", "nomic-ai/nomic-embed-text-v1.5")

# Policy chatbot RAG: chunks indexed on policy upload; /api/chat retrieves relevant excerpts via LM Studio embeddings.
POLICY_CHAT_RAG_ENABLED = os.getenv("POLICY_CHAT_RAG_ENABLED", "1").lower() in ("1", "true", "yes")
POLICY_CHAT_RAG_TOP_K = int(os.getenv("POLICY_CHAT_RAG_TOP_K", "8"))
POLICY_CHAT_RAG_CHUNK_SIZE = int(os.getenv("POLICY_CHAT_RAG_CHUNK_SIZE", "900"))
POLICY_CHAT_RAG_CHUNK_OVERLAP = int(os.getenv("POLICY_CHAT_RAG_CHUNK_OVERLAP", "120"))
POLICY_CHAT_RAG_MAX_CONTEXT_CHARS = int(os.getenv("POLICY_CHAT_RAG_MAX_CONTEXT_CHARS", "12000"))
POLICY_CHAT_RAG_EMBED_BATCH = int(os.getenv("POLICY_CHAT_RAG_EMBED_BATCH", "24"))
# Minimum cosine similarity for a chunk to be included in the LLM context (0–1).
POLICY_CHAT_RAG_MIN_SCORE = float(os.getenv("POLICY_CHAT_RAG_MIN_SCORE", "0.25"))
# If True, skip chunks indexed with a different embedding model than LM_STUDIO_EMBEDDING_MODEL.
POLICY_CHAT_RAG_SKIP_MISMATCHED_EMBED_MODEL = os.getenv(
    "POLICY_CHAT_RAG_SKIP_MISMATCHED_EMBED_MODEL", "1"
).lower() in ("1", "true", "yes")
POLICY_CHAT_RAG_EMBED_TIMEOUT_SECONDS = float(
    os.getenv("POLICY_CHAT_RAG_EMBED_TIMEOUT_SECONDS", "60")
)
# If True, keep at most one citation chunk per policy_id (highest similarity).
POLICY_CHAT_RAG_DEDUPE_CITATIONS = os.getenv(
    "POLICY_CHAT_RAG_DEDUPE_CITATIONS", "1"
).lower() in ("1", "true", "yes")

# Optional remote GRC fine-tuned model (OpenAI-compatible /v1/chat/completions, e.g. Colab + ngrok).
GRC_MODEL_BASE_URL = os.getenv("GRC_MODEL_BASE_URL", "").strip()
GRC_MODEL_NAME = os.getenv("GRC_MODEL_NAME", "grc-llama-3.3-70b")
GRC_MODEL_ENABLED = bool(GRC_MODEL_BASE_URL)


# CORS: comma-separated list of allowed origins. Defaults to local dev ports.
def _parse_origins(raw: str) -> list[str]:
    return [o.strip() for o in raw.split(",") if o.strip()]


CORS_ALLOWED_ORIGINS = _parse_origins(
    os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
)


# Get ai config.
def get_ai_config(model_choice: str = "local") -> dict:
    """Resolve base URL and model name. Default and fallback: local LM Studio."""
    choice = (model_choice or "local").strip().lower()
    if choice == "grc" and GRC_MODEL_ENABLED:
        return {"base_url": GRC_MODEL_BASE_URL.rstrip("/"), "model": GRC_MODEL_NAME}
    return {"base_url": LM_STUDIO_BASE_URL.rstrip("/"), "model": LM_STUDIO_MODEL}