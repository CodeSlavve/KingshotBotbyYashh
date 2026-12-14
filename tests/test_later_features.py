from kingshot_bot.presenters import (
    event_scores_embed,
    outpost_state,
    outposts_embed,
    ranking_embed,
    snapshot_member_rows,
    snapshot_members_embed,
)
from kingshot_bot.services import event_score_rows, rank_rows


def test_rank_rows_supports_direct_and_nested_responses():
    assert rank_rows({"rows": [{"rank": 1}]}) == [{"rank": 1}]
    assert rank_rows({"boards": [{"rows": [{"rank": 2}]}]}) == [{"rank": 2}]


def test_event_score_rows_preserves_board_name():
    rows = event_score_rows(
        {"boards": [{"name": "Overall", "rows": [{"rank": 1, "score": 50}]}]}
    )

    assert rows[0]["_board"] == "Overall"


def test_outpost_state_mentions_owner():
    text = outpost_state(
        {
            "name": "Lv. 4 Armory",
            "state": "protected",
            "owner": {"abbr": "ABC"},
        }
    )

    assert "protected" in text
    assert "ABC" in text


def test_rankings_embed_has_page_footer():
    rows = [{"rank": index, "score": index} for index in range(1, 31)]

    embed = ranking_embed(rows, 1, 25, "Kills", 1)

    assert "Page 2/2" in embed.footer.text


def test_event_scores_embed_has_page_footer():
    rows = [{"rank": index, "score": index, "_board": "Overall"} for index in range(1, 31)]

    embed = event_scores_embed(rows, 1, 25, "All Out", {})

    assert "Page 2/2" in embed.footer.text


def test_outposts_embed_has_page_footer():
    rows = [{"name": f"Outpost {index}", "state": "vulnerable"} for index in range(30)]

    embed = outposts_embed(rows, 1, 25, 1, 30)

    assert "Page 2/2" in embed.footer.text


def test_snapshot_embed_shows_captured_member_values_as_json():
    rows = snapshot_member_rows(
        {
            42: {
                "uid": 9,
                "nick_name": "Test",
                "power": 50,
                "kills": 12,
                "town_center_level": 25,
                "power_rank": 7,
                "kills_rank": 8,
                "troops": {"infantry": {"tier": 11}},
            }
        }
    )
    embed = snapshot_members_embed(
        "2026-W50",
        "2026-12-14T00:00:00+00:00",
        1200,
        1,
        rows,
        0,
        25,
    )

    assert embed.title == "Snapshot data: 2026-W50"
    assert "Alliance power: 1,200" in embed.description
    assert '"power":50' in embed.fields[0].value
    assert '"troops":{"infantry":{"tier":11}}' in embed.fields[0].value
    assert "Page 1/1" in embed.footer.text


def test_snapshot_member_rows_split_large_records_without_dropping_data():
    member = {"nick_name": "Test", "history": "x" * 1200}

    rows = snapshot_member_rows({42: member})

    assert len(rows) == 2
    assert "part 1/2" in rows[0]["name"]
    assert "part 2/2" in rows[1]["name"]
    assert "".join(
        row["data"].removeprefix("```json\n").removesuffix("\n```")
        for row in rows
    ) == '{"history":"' + ("x" * 1200) + '","nick_name":"Test"}'


def test_scheduler_checks_every_minute():
    from pathlib import Path

    source = Path("src/kingshot_bot/bot.py").read_text(encoding="utf-8")

    assert "@tasks.loop(minutes=1)" in source
