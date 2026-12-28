from pathlib import Path

from pydantic import AnyHttpUrl, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    opensearch_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:9200")
    opensearch_documents_index: str = Field(
        default="document-search-chunks-v1", pattern=r"^[a-z0-9][a-z0-9_-]{0,127}$"
    )
    storage_dir: Path = Field(
        default=PROJECT_ROOT / "data" / "documents",
        validation_alias="DOCUMENT_STORAGE_DIR",
    )
    max_document_bytes: int = Field(
        default=25 * 1024 * 1024, gt=0, validation_alias="DOCUMENT_MAX_BYTES"
    )
    document_chunk_size: int = Field(default=384, ge=64, le=510)
    document_chunk_overlap: int = Field(default=48, ge=0)
    search_candidate_limit: int = Field(default=200, ge=10, le=1000)
    search_semantic_min_score: float = Field(default=0.76, ge=0, le=1)
    search_rerank_enabled: bool = False
    search_rerank_limit: int = Field(default=10, ge=1, le=100)
    ai_chat_enabled: bool = True
    ollama_base_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:11434")
    ollama_model: str = "qwen2.5:3b"
    ollama_timeout_seconds: int = Field(default=180, ge=5, le=900)
    ollama_keep_alive: str = "30m"
    ai_temperature: float = Field(default=0.1, ge=0, le=2)
    ai_context_window: int = Field(default=4096, ge=1024, le=32768)
    ai_max_output_tokens: int = Field(default=2048, ge=64, le=8192)
    rag_top_k: int = Field(default=4, ge=1, le=20)
    rag_max_context_chars: int = Field(default=8000, ge=1000, le=100000)
    chat_history_max_messages: int = Field(default=10, ge=2, le=40)
    chat_history_max_chars: int = Field(default=4000, ge=500, le=20000)
    ai_max_concurrent_generations: int = Field(default=1, ge=1, le=4)

    @model_validator(mode="after")
    def validate_overlap(self) -> "Settings":
        if self.document_chunk_overlap > self.document_chunk_size // 2:
            raise ValueError(
                "Document chunk overlap must be at most half the chunk size."
            )
        return self

    @field_validator("storage_dir")
    @classmethod
    def root_relative_path(cls, path: Path) -> Path:
        return PROJECT_ROOT / path
