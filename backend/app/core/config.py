from pydantic_settings import BaseSettings, SettingsConfigDict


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
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
