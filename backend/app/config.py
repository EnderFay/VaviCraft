from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    DEEPSEEK_API_KEY: str = "placeholder_key"
    BASE_URL: str = "https://deepseek.com"
    DATABASE_URL: str = "postgresql+asyncpg://user:pass@localhost:5432/vavicraft"

    # Настройки автоматического чтения .env (если он появится)
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

# Экземпляр настроек для импорта в другие модули
settings = Settings()
