from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    app_db_host: str = "127.0.0.1"
    app_db_port: int = 3306
    app_db_name: str = "querymind_app"
    app_db_user: str = "querymind_app_user"
    app_db_password: SecretStr = SecretStr("")

    business_db_host: str = "127.0.0.1"
    business_db_port: int = 3306
    business_db_name: str = "querymind_sales"
    business_db_user: str = "querymind_reader"
    business_db_password: SecretStr = SecretStr("")

    postgres_db_host: str = "127.0.0.1"
    postgres_db_port: int = Field(default=5432, ge=1, le=65535)

    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-120b"
    max_query_rows: int = Field(default=500, ge=1, le=1000)
    query_timeout_seconds: int = Field(default=10, ge=1, le=30)

    schema_rag_max_tables: int = Field(default=12, ge=1, le=40)
    schema_rag_max_bytes: int = Field(default=24000, ge=2048, le=64000)

    max_sql_retries: int = Field(default=2, ge=0, le=2)

    upload_directory: Path = Path(__file__).resolve().parent.parent / ".querymind_data"
    connection_encryption_key: SecretStr = SecretStr("")
    jwt_secret: SecretStr = SecretStr("")
    access_token_minutes: int = 30

    def check_database(self, business: bool = False) -> None:
        prefix = "business" if business else "app"
        username = getattr(self, f"{prefix}_db_user")
        password = getattr(self, f"{prefix}_db_password").get_secret_value()
        if not username or username.casefold() == "root" or not password:
            raise ValueError("Dedicated database credentials are required")
        if self.app_db_name == self.business_db_name:
            raise ValueError("Application and business databases must be separate")
        if self.app_db_user == self.business_db_user:
            raise ValueError("Use separate application and business accounts")

    def token_secret(self) -> str:
        secret = self.jwt_secret.get_secret_value()
        if len(secret) < 32:
            raise ValueError("Configure a strong JWT_SECRET")
        if not 1 <= self.access_token_minutes <= 1440:
            raise ValueError("Invalid access token expiry")
        return secret


@lru_cache
def get_settings() -> Settings:
    return Settings()
