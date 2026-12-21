from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str = ""
    admin_telegram_ids: str = ""
    support_username: str = "VEXOR_IT"
    official_channel_url: str = ""
    database_url: str = "sqlite+aiosqlite:///./dev.db"
    secret_key: str = "dev-only-change-me"
    config_encryption_key: str = ""
    session_cookie_secure: bool = True
    feedback_delay_minutes: int = 60
    order_expiry_hours: int = 24

    @property
    def admin_ids(self) -> set[int]:
        return {int(x) for x in self.admin_telegram_ids.split(",") if x.strip().isdigit()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
