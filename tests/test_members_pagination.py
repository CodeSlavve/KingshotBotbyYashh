from kingshot_bot.presenters import members_embed


def test_members_embed_uses_requested_page():
    members = [{"governor_id": index, "power": index} for index in range(1, 31)]

    embed = members_embed(members, "power", 1)

    assert embed.footer.text == "Page 2/2"
    assert "26." in embed.description
    assert "25." not in embed.description
