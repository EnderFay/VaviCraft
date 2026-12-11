from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
from typing import Literal
from pydantic import SecretStr

class Settings(BaseSettings):
    DEEPSEEK_API_KEY: str = "ollama"
    BASE_URL: str = "http://localhost:11434/v1"
    DATABASE_URL: str = "postgresql+asyncpg://user:pass@localhost:5432/vavicraft"
    AI_MODEL: str = "phi3:mini"
    AI_TIMEOUT: float = 180
    DEMO_MODE: bool = False
    OLLAMA_URL: str | None = None
    SQLITE_PATH: str = str(Path(__file__).resolve().parents[1] / 'data' / 'vavicraft.db')
    COOKIE_SECURE: bool = False
    GIGACHAT_CREDENTIALS: SecretStr = SecretStr('')
    GIGACHAT_SCOPE: Literal['GIGACHAT_API_PERS', 'GIGACHAT_API_B2B', 'GIGACHAT_API_CORP'] = 'GIGACHAT_API_PERS'
    GIGACHAT_BASE_URL: str = 'https://api.giga.chat/v1'
    GIGACHAT_AUTH_URL: str = 'https://ngw.devices.sberbank.ru:9443/api/v2/oauth'
    GIGACHAT_MODEL: str = 'GigaChat'
    GIGACHAT_CA_BUNDLE_FILE: str | None = None

    @property
    def ollama_url(self) -> str:
        return (self.OLLAMA_URL or self.BASE_URL.rstrip('/').removesuffix('/v1')).rstrip('/')

    # Настройки автоматического чтения .env (если он появится)
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

# Экземпляр настроек для импорта в другие модули
settings = Settings()
