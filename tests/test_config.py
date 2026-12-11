from kingshot_bot.config import Settings
from kingshot_bot.formatting import format_number


def test_empty_admin_role_is_optional(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "token")
    monkeypatch.setenv("MIGHTPULSE_API_KEY", "api-key")
    monkeypatch.setenv("KINGDOM_ID", "1")
    monkeypatch.setenv("ALLIANCE_TAG", "ABC")
    monkeypatch.setenv("REPORT_CHANNEL_ID", "2")
    monkeypatch.setenv("ADMIN_ROLE_ID", "")

    settings = Settings()

    assert settings.admin_role_id is None


def test_number_formatter_handles_missing_api_values():
    assert format_number(None) == "unknown"
    assert format_number(1234) == "1,234"


def test_default_timezone_is_utc(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "token")
    monkeypatch.setenv("MIGHTPULSE_API_KEY", "api-key")
    monkeypatch.setenv("KINGDOM_ID", "1")
    monkeypatch.setenv("ALLIANCE_TAG", "ABC")
    monkeypatch.setenv("REPORT_CHANNEL_ID", "2")
    monkeypatch.delenv("TIMEZONE", raising=False)

    settings = Settings(_env_file=None)

    assert settings.timezone == "UTC"


def test_render_port_is_supported(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "token")
    monkeypatch.setenv("MIGHTPULSE_API_KEY", "api-key")
    monkeypatch.setenv("KINGDOM_ID", "1")
    monkeypatch.setenv("ALLIANCE_TAG", "ABC")
    monkeypatch.setenv("REPORT_CHANNEL_ID", "2")
    monkeypatch.setenv("PORT", "10000")
    monkeypatch.delenv("WEB_PORT", raising=False)

    settings = Settings(_env_file=None)

    assert settings.web_port == 10000
