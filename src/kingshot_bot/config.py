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
    dev_guild_id: int | None = None
    timezone: str = "UTC"
    data_repo_owner: str | None = None
    data_repo_name: str | None = None
    data_repo_branch: str = "main"
    data_repo_token: str | None = None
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
        "dev_guild_id",
        mode="before",
    )
    @classmethod
    def empty_optional_int(cls, value: object) -> object:
        return None if value == "" else value
