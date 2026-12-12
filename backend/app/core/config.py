from pydantic_settings import BaseSettings, SettingsConfigDict


from pydantic import Field


class Settings(BaseSettings):
    APP_NAME: str = "SK-GOV360"
    APP_ENV: str = "development"

    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 5432
    DB_NAME: str = "sk_gov360"
    DB_USER: str = "sk_gov360_app"
    DB_PASSWORD: str
    JWT_SECRET_KEY: str
    RATE_LIMIT_HMAC_KEY: str
    GRIEVANCE_ENCRYPTION_KEY: str | None = Field(default=None, repr=False)
    # Assignment-backed route enforcement remains off until migration deployment is approved.
    SCOPE_ASSIGNMENTS_ENABLED: bool = False
    NEWS_INGESTION_WORKER_ENABLED: bool = False
    NEWS_INGESTION_WORKER_CONCURRENCY: int = Field(default=1, ge=1, le=8)
    NEWS_INGESTION_POLL_SECONDS: int = Field(default=5, ge=1, le=60)
    NOTIFICATION_DELIVERY_ENABLED: bool = False
    NOTIFICATION_WORKER_CONCURRENCY: int = Field(default=1, ge=1, le=4)
    NOTIFICATION_CONTACT_ENCRYPTION_KEY: str | None = Field(default=None, repr=False)
    NOTIFICATION_CONTACT_FINGERPRINT_KEY: str | None = Field(default=None, repr=False)
    WHATSAPP_PHONE_NUMBER_ID: str | None = None
    WHATSAPP_ACCESS_TOKEN: str | None = Field(default=None, repr=False)
    WHATSAPP_GRAPH_API_VERSION: str = ""
    WHATSAPP_APPROVED_TEMPLATES_JSON: str = "{}"
    WHATSAPP_OTP_TEMPLATE_NAME: str | None = None
    WHATSAPP_OTP_TEMPLATE_LOCALE: str = "en"
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
