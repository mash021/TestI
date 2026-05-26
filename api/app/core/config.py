from functools import lru_cache
from typing import Annotated, List, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = Field(default="CRM API", alias="APP_NAME")
    app_env: Literal["dev", "staging", "prod"] = Field(default="dev", alias="APP_ENV")
    debug: bool = Field(default=False, alias="DEBUG")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_json: bool = Field(default=True, alias="LOG_JSON")

    database_url: str = Field(
        default="postgresql://crm:crm@localhost:5432/crm",
        alias="DATABASE_URL",
    )
    db_pool_min: int = Field(default=2, alias="DB_POOL_MIN")
    db_pool_max: int = Field(default=20, alias="DB_POOL_MAX")

    jwt_secret: str = Field(default="change-me", alias="JWT_SECRET")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_access_expire_minutes: int = Field(default=15, alias="JWT_ACCESS_EXPIRE_MINUTES")
    jwt_refresh_expire_days: int = Field(default=14, alias="JWT_REFRESH_EXPIRE_DAYS")
    password_min_length: int = Field(default=10, alias="PASSWORD_MIN_LENGTH")

    use_azure_ad: bool = Field(default=False, alias="USE_AZURE_AD")
    azure_tenant_id: str = Field(default="", alias="AZURE_TENANT_ID")
    azure_client_id: str = Field(default="", alias="AZURE_CLIENT_ID")
    azure_client_secret: str = Field(default="", alias="AZURE_CLIENT_SECRET")
    azure_redirect_uri: str = Field(
        default="http://localhost:5173/auth/callback", alias="AZURE_REDIRECT_URI"
    )

    use_azure_blob: bool = Field(default=False, alias="USE_AZURE_BLOB")
    azure_storage_connection_string: str = Field(
        default="", alias="AZURE_STORAGE_CONNECTION_STRING"
    )
    azure_blob_container: str = Field(default="datasets", alias="AZURE_BLOB_CONTAINER")
    mock_datasets_dir: str = Field(default="./mock_datasets", alias="MOCK_DATASETS_DIR")
    azure_max_retries: int = Field(default=3, alias="AZURE_MAX_RETRIES")

    cors_origins: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"], alias="CORS_ORIGINS"
    )

    trusted_hosts: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: ["*"], alias="TRUSTED_HOSTS"
    )

    sentry_dsn: str = Field(default="", alias="SENTRY_DSN")

    @field_validator("cors_origins", "trusted_hosts", mode="before")
    @classmethod
    def split_list(cls, v):
        if isinstance(v, str):
            return [item.strip() for item in v.split(",") if item.strip()]
        return v

    @model_validator(mode="after")
    def validate_for_env(self):
        if self.app_env == "prod":
            problems: list[str] = []
            if self.jwt_secret in ("", "change-me", "dev-secret-please-change"):
                problems.append("JWT_SECRET must be set to a strong random value")
            if self.debug:
                problems.append("DEBUG must be false in prod")
            if "*" in self.cors_origins:
                problems.append("CORS_ORIGINS must not be '*' in prod")
            if "*" in self.trusted_hosts:
                problems.append("TRUSTED_HOSTS must be set to your real host(s) in prod")
            if self.use_azure_ad and not (
                self.azure_tenant_id and self.azure_client_id and self.azure_client_secret
            ):
                problems.append("Azure AD enabled but credentials are missing")
            if self.use_azure_blob and not self.azure_storage_connection_string:
                problems.append("Azure Blob enabled but connection string missing")
            if problems:
                raise ValueError(
                    "Refusing to boot in prod with insecure config:\n- "
                    + "\n- ".join(problems)
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
