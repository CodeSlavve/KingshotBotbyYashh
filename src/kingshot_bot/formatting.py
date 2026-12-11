from datetime import UTC, datetime


def format_delta(value: int | float | None) -> str:
    if value is None:
        return "unknown"
    return f"{value:+,}"


def format_number(value: object) -> str:
    if not isinstance(value, (int, float)):
        return "unknown"
    return f"{value:,}"


def discord_timestamp(value: datetime) -> str:
    utc_value = value.astimezone(UTC)
    unix_timestamp = int(utc_value.timestamp())
    utc_text = utc_value.strftime("%d %b %Y, %H:%M UTC")
    return f"<t:{unix_timestamp}:F> ({utc_text})"


def member_name(member: dict, governor_id: int) -> str:
    return member.get("nick_name") or f"Governor {governor_id}"
