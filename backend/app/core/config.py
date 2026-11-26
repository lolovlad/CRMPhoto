from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    debug: bool = True
    app_name: str = "Photography CRM"
    seed_demo_data: bool = True

    database_url: str = "postgresql+psycopg://crm:crm_dev_password@localhost:5432/photography_crm"

    jwt_secret_key: str = "dev-only-change-this-secret-key"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 14

    minio_root_user: str = "crm_minio"
    minio_root_password: str = "crm_minio_dev_password"
    minio_endpoint: str = "localhost:9000"
    minio_bucket: str = "photos"
    minio_secure: bool = False

    redis_url: str = "redis://localhost:6379/0"

    public_base_url: str = "http://127.0.0.1:8080"
    default_organization_slug: str = "demo-studio"
    demo_password: str = ""

    loyalty_accrual_percent: int = 5
    booking_hold_minutes: int = 15
    max_upload_bytes: int = 26_214_400
    gallery_link_minutes: int = 30

    bootstrap_organization_name: str = ""
    bootstrap_organization_slug: str = ""
    bootstrap_owner_email: str = ""
    bootstrap_owner_password: str = ""
    bootstrap_owner_name: str = ""

    fcm_project_id: str = ""
    fcm_service_account_file: str = ""

    cors_origins: str = "*"

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() == "development"

    @property
    def allowed_image_types(self) -> set[str]:
        return {"image/jpeg", "image/png", "image/webp"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
