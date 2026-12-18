from functools import lru_cache
from typing import Literal
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    chat_provider: Literal['openai', 'groq'] = 'openai'
    groq_api_key: str = ''
    groq_chat_model: str = 'openai/gpt-oss-120b'
    openai_api_key: str = ''
    openai_base_url: str = ''
    openai_chat_model: str = ''
    openai_model: str = 'gpt-4.1-mini'
    openai_embedding_model: str = 'text-embedding-3-small'
    supabase_url: str = ''
    supabase_secret_key: str = ''
    supabase_service_role_key: str = ''
    database_url: str = ''
    admin_ingest_key: str = ''
    storage_bucket: str = 'policy-documents'
    upstash_redis_rest_url: str = ''
    upstash_redis_rest_token: str = ''
    policy_cache_version: str = Field('v1', min_length=1, max_length=64, pattern=r'^[A-Za-z0-9_-]+$')
    api_rate_limit_per_minute: int = Field(15, ge=1, le=10000)
    frontend_origin: str = 'http://localhost:5173'
    chunk_size: int = Field(1400, ge=300, le=6000)
    chunk_overlap: int = Field(200, ge=0)
    hybrid_candidates: int = Field(20, ge=5, le=50)
    context_chunks: int = Field(5, ge=3, le=5)
    rrf_k: int = Field(60, ge=1)
    min_rerank_score: float = Field(0.25, ge=0, le=1)
    rerank_fallback: Literal['rrf', 'lexical', 'model'] = 'lexical'
    policy_fast_mode: bool = True
    policy_semantic_review: bool = False
    max_pdf_mb: int = Field(20, ge=1, le=50)

    @model_validator(mode='after')
    def validate_config(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError('CHUNK_OVERLAP must be smaller than CHUNK_SIZE')
        return self

    @property
    def chat_model(self):
        return self.openai_chat_model or self.openai_model

    @property
    def supabase_api_key(self):
        return self.supabase_secret_key or self.supabase_service_role_key

    @property
    def supabase_headers(self):
        headers = {'apikey': self.supabase_api_key}
        # New sb_secret keys are not JWTs; only legacy keys belong in Bearer auth.
        if self.supabase_api_key.startswith('eyJ'):
            headers['Authorization'] = f'Bearer {self.supabase_api_key}'
        return headers

    @property
    def ready(self):
        return all((self.openai_api_key, self.database_url, self.supabase_url,
                    self.supabase_api_key, self.groq_api_key if self.chat_provider == 'groq' else True))


@lru_cache
def settings():
    return Settings()
