import json
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file='settings.env',
        env_file_encoding='utf-8',
        extra='ignore'
    )

    # Core (required)
    MAIN_SHEET_ID: str
    MAIN_SHEET_NAME: str
    GOOGLE_KEY_PATH: str
    HEADER_KEY_COLUMNS_JSON: str = '["CHECK", "Product_name", "Product_pack"]'
    WORKERS: int = 1
    SLEEP_TIME: int = 5

    @property
    def HEADER_KEY_COLUMNS(self) -> List[str]:
        return json.loads(self.HEADER_KEY_COLUMNS_JSON)


settings = Settings()

