from datetime import UTC, datetime
from zoneinfo import ZoneInfo


EVENT_TIME_FORMAT = "%Y-%m-%d %H:%M"


def parse_event_time(value: str, timezone: ZoneInfo) -> datetime:
    try:
        local_time = datetime.strptime(value, EVENT_TIME_FORMAT)
    except ValueError as exc:
        raise ValueError("Use YYYY-MM-DD HH:MM in the bot's configured timezone.") from exc
    if local_time.strftime(EVENT_TIME_FORMAT) != value:
        raise ValueError("Use YYYY-MM-DD HH:MM in the bot's configured timezone.")

    event_time = local_time.replace(tzinfo=timezone)
    round_trip = event_time.astimezone(UTC).astimezone(timezone).replace(tzinfo=None)
    if round_trip != local_time:
        raise ValueError("That local time does not exist because of a daylight-saving change.")
    return event_time
