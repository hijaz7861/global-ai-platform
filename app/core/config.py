"""Environment-backed application settings."""
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Global AI Platform"
    app_version: str = "0.2.0"
    environment: str = "development"
    database_url: str = "sqlite:///./global_ai_platform.db"
    secret_key: str | None = None
    workforce_message_encryption_key: SecretStr | None = None
    workforce_message_previous_encryption_keys: SecretStr = SecretStr("")
    workforce_message_send_limit: int = Field(default=20, ge=1, le=100)
    workforce_message_send_window_minutes: int = Field(default=5, ge=1, le=60)
    previous_secret_keys: str = ""
    access_token_expire_minutes: int = Field(default=30, ge=5, le=1440)
    refresh_token_expire_days: int = Field(default=30, ge=1, le=90)
    mfa_enrollment_expire_minutes: int = Field(default=10, ge=5, le=30)
    order_payment_expire_minutes: int = Field(default=30, ge=5, le=10080)
    password_reset_token_expire_minutes: int = Field(default=30, ge=5, le=120)
    auth_login_attempt_limit: int = Field(default=10, ge=3, le=100)
    auth_login_window_minutes: int = Field(default=15, ge=1, le=1440)
    auth_account_lockout_threshold: int = Field(default=10, ge=3, le=100)
    auth_account_lockout_minutes: int = Field(default=15, ge=1, le=1440)
    password_reset_request_limit: int = Field(default=5, ge=1, le=100)
    password_reset_window_minutes: int = Field(default=15, ge=1, le=1440)
    email_verification_token_expire_minutes: int = Field(default=30, ge=5, le=120)
    require_email_verification: bool = True
    auth_register_attempt_limit: int = Field(default=5, ge=1, le=100)
    auth_register_window_minutes: int = Field(default=60, ge=1, le=1440)
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None
    smtp_starttls: bool = True
    platform_admin_emails: str = ""
    trusted_proxy_ips: str = ""
    ai_live_calls_enabled: bool = False
    ai_auto_failover_enabled: bool = False
    ai_primary_provider: str = "openai-compatible"
    ai_fallback_provider: str | None = None
    ai_allow_local_endpoints: bool = False
    ai_api_key: str | None = None
    ai_base_url: str | None = None
    ai_model: str | None = None
    ai_fallback_api_key: str | None = None
    ai_fallback_base_url: str | None = None
    ai_fallback_model: str | None = None
    ai_timeout_seconds: int = Field(default=20, ge=1, le=120)
    ai_max_output_tokens: int = Field(default=512, ge=1, le=2048)
    ai_max_response_bytes: int = Field(default=1048576, ge=1024, le=10485760)
    ai_daily_request_limit: int = Field(default=0, ge=0, le=10000)
    ai_daily_token_limit: int = Field(default=0, ge=0, le=10000000)
    ai_provider_circuit_breaker_enabled: bool = False
    ai_provider_circuit_breaker_failure_threshold: int = Field(default=3, ge=1, le=20)
    ai_provider_circuit_breaker_cooldown_seconds: int = Field(default=60, ge=1, le=3600)
    ai_provider_circuit_breaker_probe_lease_seconds: int = Field(default=30, ge=5, le=300)
    maintenance_interval_seconds: int = Field(default=3600, ge=60, le=86400)
    maintenance_poll_seconds: float = Field(default=30.0, ge=1, le=300)
    maintenance_order_limit: int = Field(default=100, ge=1, le=500)
    maintenance_role_entitlement_limit: int = Field(default=100, ge=1, le=500)

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_driver(cls, value: str) -> str:
        """Use the installed psycopg 3 driver for standard hosted PostgreSQL URLs."""
        if not isinstance(value, str):
            return value
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


def validate_runtime_settings(config: "Settings") -> None:
    """Fail closed on unsafe production configuration without exposing secret values."""
    if config.environment.strip().lower() != "production":
        return
    if not config.secret_key or len(config.secret_key) < 32:
        raise RuntimeError("Production requires a SECRET_KEY of at least 32 characters")
    if not config.database_url.lower().startswith(("postgresql://", "postgresql+")):
        raise RuntimeError("Production requires PostgreSQL; SQLite is for local development only")
    if config.workforce_message_encryption_key is None:
        raise RuntimeError("Production requires WORKFORCE_MESSAGE_ENCRYPTION_KEY")
    from cryptography.fernet import Fernet

    current_key = config.workforce_message_encryption_key.get_secret_value()
    previous_keys = config.workforce_message_previous_encryption_keys.get_secret_value()
    for key in [current_key, *[item.strip() for item in previous_keys.split(",") if item.strip()]]:
        try:
            Fernet(key.encode("ascii"))
        except (ValueError, UnicodeEncodeError):
            raise RuntimeError(
                "Workforce message encryption keys must be valid Fernet keys"
            ) from None


settings = Settings()
