from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    discord_token: str = Field(min_length=1)
    mightpulse_api_key: str = Field(min_length=1)
    kingdom_id: int = Field(gt=0)
    alliance_tag: str = Field(min_length=1)
    report_channel_id: int = Field(gt=0)
    admin_role_id: int | None = None
    summary_channel_id: int | None = None
    summary_hour: int = Field(default=9, ge=0, le=23)
    alert_channel_id: int | None = None
    alliance_aid: int | None = None
    outpost_alert_interval_minutes: int = Field(default=10, ge=1, le=60)
    dev_guild_id: int | None = None
    timezone: str = "UTC"
    database_path: Path = Path("./data/kingshot.db")
    mightpulse_timeout_seconds: float = Field(default=75, gt=0)
    web_port: int = Field(
        default=8000,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("WEB_PORT", "PORT"),
    )

    @field_validator(
        "admin_role_id",
        "summary_channel_id",
        "alert_channel_id",
        "alliance_aid",
        "dev_guild_id",
        mode="before",
    )
    @classmethod
    def empty_optional_int(cls, value: object) -> object:
        return None if value == "" else value
