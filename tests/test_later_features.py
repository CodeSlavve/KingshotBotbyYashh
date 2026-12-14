from kingshot_bot.presenters import (
    event_scores_embed,
    outpost_state,
    outposts_embed,
    ranking_embed,
    snapshots_embed,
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


def test_snapshots_embed_lists_period_and_database_metadata():
    embed = snapshots_embed(
        [
            {
                "period": "2026-W50",
                "captured_at": "2026-12-14T00:00:00+00:00",
                "alliance_power": 1200,
                "member_count": 24,
            }
        ],
        0,
        25,
    )

    assert "`2026-W50`" in embed.description
    assert "members 24" in embed.description
    assert "Page 1/1" in embed.footer.text


def test_scheduler_checks_every_minute():
    from pathlib import Path

    source = Path("src/kingshot_bot/bot.py").read_text(encoding="utf-8")

    assert "@tasks.loop(minutes=1)" in source
