from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # =========================
    # Qdrant
    # =========================
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "applicants_v1"
    QDRANT_VECTOR_SIZE: int = 128

    # =========================
    # Neo4j
    # =========================
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "password"

    # =========================
    # Groq / LLM
    # =========================
    GROQ_API_KEY: str = ""  # MUST come from .env
    GROQ_MODEL: str = "llama-3.1-8b-instant"

    # =========================
    # Encoder
    # =========================
    ENCODER_DIR: str = "artifacts/encoder"
    ENCODER_WEIGHTS: str = "encoder_best.pt"
    ENCODER_SCALER: str = "scaler.joblib"
    ENCODER_FEATURES: str = "feature_cols.joblib"

    # =========================
    # Retrieval
    # =========================
    TOPK_POS: int = 6
    TOPK_NEG: int = 6


settings = Settings()
# configs/settings.py
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # =========================
    # Qdrant
    # =========================
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "applicants_v1"
    QDRANT_VECTOR_SIZE: int = 128

    # =========================
    # Neo4j
    # =========================
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "password"

    # =========================
    # Groq / LLM
    # =========================
    GROQ_API_KEY: str = "donne ton API"
    GROQ_MODEL: str = "llama-3.1-8b-instant"

    # =========================
    # Encoder
    # =========================
    ENCODER_DIR: str = "artifacts/encoder"
    ENCODER_WEIGHTS: str = "encoder_best.pt"
    ENCODER_SCALER: str = "scaler.joblib"
    ENCODER_FEATURES: str = "feature_cols.joblib"

    # =========================
    # Retrieval
    # =========================
    TOPK_POS: int = 6
    TOPK_NEG: int = 6

    # =========================
    # Decision policy (NEW)
    # =========================
    # If ring_score >= this => must not APPROVE
    RING_REVIEW_THRESHOLD: float = 0.50
    RING_REJECT_THRESHOLD: float = 0.75


settings = Settings()
