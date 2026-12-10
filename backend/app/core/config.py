from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "PolicyLens AI API"
    environment: str = "development"

    database_url: str = "postgresql+psycopg://localhost/policylens_dev"

    # Alembic needs a session-level (non-pooled) connection to run DDL.
    # Unset everywhere except migrations: the app itself always uses
    # database_url, which on Supabase should point at the pgbouncer
    # pooler — see docs/SUPABASE_MIGRATION.md.
    direct_database_url: str | None = None

    @field_validator("database_url", "direct_database_url")
    @classmethod
    def _use_psycopg_driver(cls, v: str | None) -> str | None:
        # Render (and most managed Postgres providers) hand out a plain
        # postgresql:// URL, which SQLAlchemy would otherwise try to open
        # with psycopg2 (not installed here — this project uses psycopg3).
        # Rewriting the scheme here means a provider's connection string
        # can be used as-is, no manual edit needed.
        if v and v.startswith("postgresql://"):
            return "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    # See app/services/storage.py — unset keeps the local-filesystem dev
    # stand-in; set all four to use Cloudflare R2 (S3-compatible) instead,
    # required on any host with an ephemeral filesystem (e.g. Render free
    # web services, which wipe local files on every restart/spin-down).
    object_storage_bucket: str | None = None
    object_storage_endpoint_url: str | None = None
    object_storage_access_key_id: str | None = None
    object_storage_secret_access_key: str | None = None

    redis_url: str = "redis://localhost:6379/0"

    # Wrapped behind an internal LLMClient interface — see app/services/llm.py.
    # Unset until a provider/key is actually configured; the structuring
    # pass fails loudly rather than fabricating extracted facts.
    llm_provider: str = "unset"
    llm_api_key: str | None = None
    llm_model: str = "unset"

    # Local, offline embedding model (fastembed) — no API key needed for
    # MVP scale. Swap to a hosted embedding API behind the same interface
    # (app/services/embeddings.py) later if quality/scale demands it. A
    # static (non-transformer) model, not an ONNX transformer like
    # all-MiniLM-L6-v2 — see app/services/embeddings.py for why.
    embedding_model: str = "minishlab/potion-base-8M"
    embedding_dimensions: int = 256

    # OTP-based auth (no passwords, per docs/TRD.md §2)
    jwt_secret: str = "dev-only-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expires_minutes: int = 60 * 24 * 7
    otp_expires_minutes: int = 5

    # Wrapped behind an internal EmailClient interface — see app/services/email.py.
    # Unset means dev mode: no email is sent, and the OTP code is returned
    # directly in the API response instead (never do that once this is set).
    email_provider: str = "unset"
    brevo_api_key: str | None = None
    brevo_sender_email: str | None = None

    # Local filesystem stands in for S3-compatible object storage until
    # OBJECT_STORAGE_BUCKET is configured — see app/services/storage.py.
    local_storage_dir: str = "storage"

    # Must be overridden with the real deployed frontend origin(s) before
    # any non-local deployment — the dev default allows nothing else.
    cors_origins: list[str] = ["http://localhost:3000"]

    # Gates GET /admin/metrics (docs/BUILD_ORDER.md Milestone 4). Dev default
    # is intentionally not a secret — must be overridden before any
    # non-local deployment, same caveat as the OTP dev-mode stub.
    admin_api_key: str = "dev-only-insecure-admin-key-change-me"


settings = Settings()
