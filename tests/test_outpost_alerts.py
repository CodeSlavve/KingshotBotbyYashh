from kingshot_bot.services import outpost_alert


def test_vulnerability_alert_is_sent_once():
    previous = {"outpost_id": 22, "state": "protected", "owner": {"aid": 1}}
    current = {"outpost_id": 22, "state": "vulnerable", "owner": {"aid": 1}}

    assert outpost_alert(current, previous, 1) is not None
    assert outpost_alert(current, current, 1) is None


def test_vulnerability_alert_ignores_other_alliances():
    current = {"outpost_id": 22, "state": "vulnerable", "owner": {"aid": 2}}

    assert outpost_alert(current, None, 1) is None


def test_owner_change_identifies_alliance_capture():
    previous = {"outpost_id": 22, "state": "protected", "owner": {"aid": 2, "abbr": "OLD"}}
    current = {"outpost_id": 22, "state": "protected", "owner": {"aid": 1, "abbr": "NEW"}}

    alert = outpost_alert(current, previous, 1)

    assert alert is not None
    assert "captured" in alert


def test_owner_change_ignores_unrelated_alliances():
    previous = {"outpost_id": 22, "state": "protected", "owner": {"aid": 2, "abbr": "OLD"}}
    current = {"outpost_id": 22, "state": "protected", "owner": {"aid": 3, "abbr": "NEW"}}

    assert outpost_alert(current, previous, 1) is None


def test_scheduler_checks_every_minute():
    from pathlib import Path

    source = Path("src/kingshot_bot/bot.py").read_text(encoding="utf-8")

    assert "@tasks.loop(minutes=1)" in source
