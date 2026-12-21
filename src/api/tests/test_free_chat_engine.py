"""engines/free_chat.py (#139): pure rules of a free chat."""

import pytest

from app.engines.categories import SkillCategory
from app.engines.free_chat import MAX_CHAT_MESSAGES, chat_partners, chat_topic, next_turn


def test_every_message_but_the_last_keeps_the_chat_going():
    for sent in range(MAX_CHAT_MESSAGES - 1):
        turn = next_turn(sent)
        assert (turn.player_messages, turn.closing) == (sent + 1, False)


def test_the_last_message_gets_the_goodbye():
    turn = next_turn(MAX_CHAT_MESSAGES - 1)

    assert (turn.player_messages, turn.closing) == (MAX_CHAT_MESSAGES, True)


@pytest.mark.parametrize("sent", [MAX_CHAT_MESSAGES, MAX_CHAT_MESSAGES + 1, -1])
def test_a_full_or_impossible_chat_takes_no_more_messages(sent):
    with pytest.raises(ValueError):
        next_turn(sent)


def test_the_partners_are_the_npcs_of_completed_quests_each_once_in_order():
    assert chat_partners(["alex", "olivia", "alex", "mia"]) == ["alex", "olivia", "mia"]
    assert chat_partners([]) == []


def test_the_players_choice_of_topic_wins_over_the_suggestion():
    assert chat_topic(SkillCategory.PAST_SIMPLE, None) == SkillCategory.PAST_SIMPLE
    assert chat_topic(SkillCategory.PAST_SIMPLE, SkillCategory.PREPOSITIONS) == SkillCategory.PREPOSITIONS
