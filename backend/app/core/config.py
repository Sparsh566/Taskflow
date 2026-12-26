import secrets
from typing import Annotated, List, Optional, Literal
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

EnvironmentType = Literal["development", "demo", "staging", "production"]

class Settings(BaseSettings):
    PROJECT_NAME: str = "TaskFlow"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: EnvironmentType = "development"

    # Never ship a hardcoded production secret. In dev/demo, generate an ephemeral key if unset.
    SECRET_KEY: Optional[str] = None
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60  # 1 hour default

    # SQLite by default for local dev/tests; PostgreSQL (Supabase) required in staging/production
    DATABASE_URL: str = "sqlite:///./taskflow.db"

    # Explicit CORS allowlist (JSON array or comma-separated string in env)
    BACKEND_CORS_ORIGINS: Annotated[List[str], NoDecode] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ]

    # Demo & Seed Controls (strictly disabled in staging/production)
    ENABLE_DEMO_PERSONA_SWITCH: bool = False
    ENABLE_SEED_DATA: bool = False

    # GitHub Integration (Phase 3.3)
    GITHUB_API_BASE_URL: str = "https://api.github.com"
    GITHUB_APP_ID: Optional[str] = None
    GITHUB_APP_PRIVATE_KEY: Optional[str] = None
    GITHUB_WEBHOOK_SECRET: Optional[str] = None
    GITHUB_DEFAULT_TOKEN: Optional[str] = None

    # Supabase Integration (PostgreSQL, Auth & Private Storage)
    SUPABASE_URL: Optional[str] = None
    SUPABASE_SERVICE_ROLE_KEY: Optional[str] = None
    SUPABASE_KEY: Optional[str] = None  # Deprecated alias; backend only
    SUPABASE_JWT_SECRET: Optional[str] = None  # Optional legacy HS256 fallback
    SUPABASE_JWKS_URL: Optional[str] = None  # Auto-derived from SUPABASE_URL if unset
    SUPABASE_STORAGE_BUCKET: str = "taskflow-evidence"
    MAX_EVIDENCE_FILE_SIZE_BYTES: int = 25 * 1024 * 1024  # 25 MB
    SIGNED_URL_EXPIRES_SECONDS: int = 300  # 5 minutes

    # Admin bootstrap (env-only; never hardcoded defaults)
    INITIAL_ADMIN_EMAIL: Optional[str] = None
    INITIAL_ADMIN_PASSWORD: Optional[str] = None

    # Google OAuth (configured via Supabase Auth in production)
    GOOGLE_CLIENT_ID: Optional[str] = None

    # Request & Auth Security Controls
    MAX_REQUEST_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB
    AUTH_RATE_LIMIT_PER_MINUTE: int = 20
    REQUIRE_ADMIN_MFA: bool = True

    # Optional AI Verification Provider (Phase 3.4)
    AI_PROVIDER: Optional[str] = None  # e.g. "gemini" | "openai" | "anthropic"
    AI_API_KEY: Optional[str] = None

    model_config = SettingsConfigDict(case_sensitive=True, env_file=".env", extra="ignore")

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value):
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                import json
                return json.loads(stripped)
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    def model_post_init(self, __context) -> None:
        if self.ENVIRONMENT in ("production", "staging"):
            if not self.SECRET_KEY or len(self.SECRET_KEY) < 32:
                raise ValueError(
                    "SECRET_KEY must be explicitly set to a strong value (>= 32 chars) "
                    f"when ENVIRONMENT={self.ENVIRONMENT}."
                )
            if self.ENABLE_DEMO_PERSONA_SWITCH:
                raise ValueError(
                    f"ENABLE_DEMO_PERSONA_SWITCH must be False when ENVIRONMENT={self.ENVIRONMENT}."
                )
            if any(origin == "*" for origin in self.BACKEND_CORS_ORIGINS):
                raise ValueError(
                    f"Wildcard CORS origin '*' is forbidden when ENVIRONMENT={self.ENVIRONMENT}."
                )
        else:
            if not self.SECRET_KEY:
                # Ephemeral secret for local dev/demo/tests so no static secret exists in repo
                self.SECRET_KEY = secrets.token_hex(32)

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def is_demo(self) -> bool:
        return self.ENVIRONMENT == "demo"

    @property
    def demo_persona_enabled(self) -> bool:
        return self.ENVIRONMENT == "demo" and self.ENABLE_DEMO_PERSONA_SWITCH

    @property
    def should_seed_data(self) -> bool:
        return self.ENVIRONMENT in ("development", "demo") and self.ENABLE_SEED_DATA

    @property
    def supabase_backend_key(self) -> Optional[str]:
        return self.SUPABASE_SERVICE_ROLE_KEY or self.SUPABASE_KEY

    @property
    def supabase_jwks_url(self) -> Optional[str]:
        if self.SUPABASE_JWKS_URL:
            return self.SUPABASE_JWKS_URL.strip()
        if self.SUPABASE_URL:
            return f"{self.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
        return None

    @property
    def supabase_jwt_issuer(self) -> Optional[str]:
        if self.SUPABASE_URL:
            return f"{self.SUPABASE_URL.rstrip('/')}/auth/v1"
        return None


settings = Settings()
