from kingshot_bot.snapshots import normalize_alliance_payload, normalize_kills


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


def test_normalize_kills_rejects_missing_data_sentinel():
    assert normalize_kills(1_796_672_931) is None
    assert normalize_kills(1_874_045) == 1_874_045
    assert normalize_kills(None) is None
