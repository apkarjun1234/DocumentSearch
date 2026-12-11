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
