from kingshot_bot.presenters import (
    event_scores_embed,
    outpost_state,
    outposts_embed,
    ranking_embed,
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
