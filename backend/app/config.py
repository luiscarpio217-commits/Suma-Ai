"""App configuration. All secrets come from environment / .env — never hardcode."""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str = ""
    beta_emails: str = ""
    public_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = ""
    database_url: str = "sqlite:///./suma.db"
    upload_dir: str = "./uploads"
    tax_set_aside_pct: float = 0.25
    # Lower confidence suppresses category suggestions. All captures require review.
    confidence_gate: float = 0.85
    extraction_daily_limit: int = 0


settings = Settings()
Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
