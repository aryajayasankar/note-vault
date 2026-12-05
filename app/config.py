from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    # model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=True)
    # model_config = SettingsConfigDict(env_file=".env")

    app_name: str = "Note Vault"
    debug: bool = False
    database_url: str


    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15

@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
# settings = get_settings.cache_clear()