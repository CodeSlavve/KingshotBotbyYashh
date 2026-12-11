from kingshot_bot.snapshots import normalize_alliance_payload


def test_normalize_full_member_payload():
    power, members = normalize_alliance_payload(
        {
            "alliance": {"power": 1000},
            "members": [
                {
                    "governor_id": 42,
                    "player": {
                        "uid": 9,
                        "nick_name": "Test",
                        "power": 50,
                        "kills": 12,
                        "town_center_level": 25,
                    },
                    "ranks": {"power_rank": 7, "kills_rank": 8},
                    "troops": {"infantry": {"tier": 11}},
                }
            ],
        }
    )

    assert power == 1000
    assert members[42]["power_rank"] == 7
    assert members[42]["troops"]["infantry"]["tier"] == 11
