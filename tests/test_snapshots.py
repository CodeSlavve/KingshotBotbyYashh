from kingshot_bot.snapshots import normalize_alliance_payload, normalize_kills


def test_normalize_member_growth_fields():
    power, members = normalize_alliance_payload(
        {
            "alliance": {"power": 1000},
            "members": [
                {
                    "governor_id": 42,
                    "player": {
                        "nick_name": "Test",
                        "power": 50,
                        "kills": 12,
                        "town_center_level": 25,
                    },
                    "ranks": {"power_rank": 7},
                }
            ],
        }
    )

    assert power == 1000
    assert members[42]["power"] == 50
    assert members[42]["kills"] == 12
    assert members[42]["town_center_level"] == 25
    assert members[42]["power_rank"] == 7


def test_normalize_kills_rejects_missing_data_sentinel():
    assert normalize_kills(1_796_672_931) is None
    assert normalize_kills(1_874_045) == 1_874_045
    assert normalize_kills(None) is None
