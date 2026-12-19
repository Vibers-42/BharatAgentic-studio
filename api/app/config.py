"""Reads every setting from environment variables in one place.
Other files import `settings` instead of calling os.getenv themselves."""

import os
from dataclasses import dataclass
from urllib.parse import quote


def _database_url() -> str:
    """Use DATABASE_URL if given, else build it from the POSTGRES_* values in .env.
    quote() keeps passwords with symbols like @ or / from breaking the URL."""
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    user = quote(os.getenv("POSTGRES_USER", "bharat"), safe="")
    password = quote(os.getenv("POSTGRES_PASSWORD", ""), safe="")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    name = os.getenv("POSTGRES_DB", "bharatagent")
    return f"postgresql://{user}:{password}@{host}:{port}/{name}"


@dataclass(frozen=True)
class Settings:
    database_url: str = _database_url()
    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434")
    mcp_url: str = os.getenv("MCP_URL", "http://localhost:8100/mcp")
    upload_dir: str = os.getenv("UPLOAD_DIR", "./uploads")

    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    gemini_base_url: str = os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    groq_base_url: str = os.getenv("GROQ_BASE_URL", "https://api.groq.com")
    ollama_chat_model: str = os.getenv("OLLAMA_CHAT_MODEL", "qwen3:14b")
    ollama_backup_model: str = os.getenv("OLLAMA_BACKUP_MODEL", "qwen2.5:3b")
    # Most tokens a local model may write for one reply. A small model can fall into a repetition loop;
    # without a cap one question once ran for 11 minutes (40,960 tokens).
    ollama_num_predict: int = int(os.getenv("OLLAMA_NUM_PREDICT", "1536"))
    # Privacy: true means no question or document text is ever sent to a cloud LLM API, for anyone.
    local_only: bool = os.getenv("LOCAL_ONLY", "false").lower() in ("1", "true", "yes")
    ollama_embed_model: str = os.getenv("OLLAMA_EMBED_MODEL", "bge-m3")

    # Retrieval: how many chunks reach the model, and the lowest cosine similarity that counts as relevant.
    top_k: int = int(os.getenv("RAG_TOP_K", "5"))
    min_similarity: float = float(os.getenv("RAG_MIN_SIMILARITY", "0.50"))
    # Hybrid search: keyword (full-text) results are merged with the vector results (reciprocal rank fusion).
    hybrid_search: bool = os.getenv("RAG_HYBRID", "true").lower() in ("1", "true", "yes")
    # Reranking: re-score the merged candidates (similarity + question-word coverage) and drop near-duplicates.
    rerank: bool = os.getenv("RAG_RERANK", "true").lower() in ("1", "true", "yes")
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "20"))

    github_token: str = os.getenv("GITHUB_TOKEN", "")

    # Sign in with GitHub / Google (OAuth). Each provider is offered only when both its values are set. PUBLIC_URL
    # is the address people open the app at; the providers send them back to PUBLIC_URL/api/auth/oauth/<name>/callback.
    public_url: str = os.getenv("PUBLIC_URL", "http://localhost:3000").rstrip("/")
    github_client_id: str = os.getenv("GITHUB_CLIENT_ID", "")
    github_client_secret: str = os.getenv("GITHUB_CLIENT_SECRET", "")
    google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "")
    google_client_secret: str = os.getenv("GOOGLE_CLIENT_SECRET", "")
    usd_to_inr: float = float(os.getenv("USD_TO_INR", "84"))

    # Phase 8 accounts. COOKIE_SECURE must be true when the app is served over HTTPS (production); it stays
    # false for http://localhost, where browsers would otherwise drop the cookie.
    session_hours: int = int(os.getenv("SESSION_HOURS", "24"))
    cookie_secure: bool = os.getenv("COOKIE_SECURE", "false").lower() in ("1", "true", "yes")
    invitation_days: int = int(os.getenv("INVITATION_DAYS", "7"))
    history_messages: int = int(os.getenv("CHAT_HISTORY_MESSAGES", "4"))  # earlier messages a follow-up sees

    # Task 5 (R4): requests per minute for each signed-in person (or address when signed out). Past the limit the
    # api answers 429 with Retry-After. Sign-in has its own limit (10 failures in 10 minutes); share links have theirs.
    rate_ask_per_min: int = int(os.getenv("RATE_ASK_PER_MIN", "20"))        # asking questions, generating agents
    rate_upload_per_min: int = int(os.getenv("RATE_UPLOAD_PER_MIN", "10"))  # adding or replacing documents
    rate_write_per_min: int = int(os.getenv("RATE_WRITE_PER_MIN", "60"))    # every other change


settings = Settings()
