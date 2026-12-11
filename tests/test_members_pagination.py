from kingshot_bot.presenters import members_embed


def test_members_embed_uses_requested_page():
    members = [{"governor_id": index, "power": index} for index in range(1, 31)]

    embed = members_embed(members, "power", 1)

    assert embed.footer.text == "Page 2/2"
    assert "26." in embed.description
    assert "25." not in embed.description


def test_members_embed_shows_sentinel_kills_as_unknown():
    members = [{"governor_id": 1, "kills": 1_796_672_931, "town_center_level": 16}]

    embed = members_embed(members, "kills", 0)

    assert "unknown kills" in embed.description
