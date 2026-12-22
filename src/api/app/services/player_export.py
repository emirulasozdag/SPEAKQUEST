"""Download my data (#135): everything the game stores about one player, as one JSON document.

Built when it is asked for and never stored on the server. Only reads; nothing is changed.

Every column of the player's rows is copied, so a column added later is exported without a change
here. A table added later is not: tests/test_player_export.py fails until it is listed below. Left
out on purpose: the password hash and the token version (the account section names its fields),
the other players' data (every query is filtered by the player's id) and `user_id` itself, which
is the same on every row.
"""

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.models.badge import PlayerBadge
from app.models.content import Location, Npc, QuestTemplate
from app.content.exercise_bank import public_id
from app.content.reading import public_question_id, reading_bank
from app.models.dialogue import DialogueMessage, MessageHelp
from app.models.exercise import ExerciseAnswer, ExerciseRound
from app.models.free_chat import FreeChat
from app.models.learning import LanguageError, PlacementSkill, ReviewCard, SkillObservation
from app.models.player import PlayerProfile
from app.models.quest_progress import QuestProgress
from app.models.reading import ReadingAnswer
from app.models.story import NpcRelationship, StoryDecision, StoryState
from app.models.user import User

EXPORT_FORMAT = "speakquest-player-data"
EXPORT_VERSION = 1

# The only account fields in the file; the password hash and the token version never are
ACCOUNT_FIELDS = ("email", "created_at")

# Tables with one row per player: exported as one object, or null when there is none yet
SINGLE_ROW_SECTIONS: dict[type, str] = {
    PlayerProfile: "character",
    StoryState: "story",
}

# Tables with many rows per player, keyed by user_id, oldest first. Quests and free chats (#139)
# carry their conversation: a dialogue message belongs to one quest_progress or one free chat, and
# the help for a line to its message.
LIST_SECTIONS: dict[type, str] = {
    QuestProgress: "quests",
    FreeChat: "chats",
    StoryDecision: "decisions",
    NpcRelationship: "trust",
    LanguageError: "mistakes",
    SkillObservation: "skill_observations",
    PlacementSkill: "level_test",
    ReviewCard: "review_cards",
    ExerciseRound: "exercise_rounds",
    ExerciseAnswer: "exercise_answers",
    ReadingAnswer: "reading_answers",
    PlayerBadge: "badges",
}

# Tables that hang below quest_progress or free_chats, exported inside each quest or chat
NESTED_MODELS = (DialogueMessage, MessageHelp)

# Never in the file: the player's id, and the secret that mixes the options of an exercise round,
# from which the right answers of an open round could be worked out (#176)
HIDDEN_COLUMNS = ("user_id", "shuffle_key")


def export_player_data(db: Session, user: User) -> dict[str, Any]:
    """Everything stored about this player. Works before the character exists too."""
    uid = user.id
    data: dict[str, Any] = {
        "format": EXPORT_FORMAT,
        "version": EXPORT_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "account": {field: _plain(getattr(user, field)) for field in ACCOUNT_FIELDS},
    }
    for model, section in SINGLE_ROW_SECTIONS.items():
        row = db.scalar(select(model).where(model.user_id == uid))
        data[section] = _row(row) if row is not None else None
    for model, section in LIST_SECTIONS.items():
        rows = db.scalars(select(model).where(model.user_id == uid).order_by(model.id))
        data[section] = [_row(row) for row in rows]

    # Without the mark of the question, from which its right answer could be worked out (#176)
    for row in data["exercise_rounds"]:
        row["exercise_ids"] = [public_id(key) for key in row["exercise_ids"]]
    for row in data["exercise_answers"]:
        row["exercise_id"] = public_id(row["exercise_id"])
    for row in data["reading_answers"]:
        row["question_id"] = public_question_id(row["question_id"])
        text = reading_bank().by_id.get(row["text_id"])
        row["text_title"] = text.title if text else None
    _add_names(db, data)
    _add_conversations(db, uid, data["quests"], data["chats"])
    return data


def export_filename(day: date) -> str:
    return f"speakquest-my-data-{day.isoformat()}.json"


def _add_names(db: Session, data: dict[str, Any]) -> None:
    """Next to each id of a quest, NPC or place, the name the player saw in the game."""
    quests = dict(db.execute(select(QuestTemplate.id, QuestTemplate.title)).all())
    npcs = dict(db.execute(select(Npc.id, Npc.name)).all())
    places = dict(db.execute(select(Location.id, Location.name)).all())
    for row in data["quests"] + data["decisions"]:
        row["quest_title"] = quests.get(row["quest_template_id"])
    for row in data["trust"] + data["chats"]:
        row["npc_name"] = npcs.get(row["npc_id"])
    if data["story"] is not None:
        data["story"]["current_location_name"] = places.get(data["story"]["current_location_id"])


def _add_conversations(db: Session, uid: int, quests: list[dict[str, Any]], chats: list[dict[str, Any]]) -> None:
    """Each quest's and chat's messages in the order they were written, each with the help asked for it."""
    my_quests = select(QuestProgress.id).where(QuestProgress.user_id == uid)
    my_chats = select(FreeChat.id).where(FreeChat.user_id == uid)
    messages = db.scalars(
        select(DialogueMessage)
        .where(DialogueMessage.quest_progress_id.in_(my_quests) | DialogueMessage.free_chat_id.in_(my_chats))
        .order_by(DialogueMessage.id)
    ).all()
    helps = db.scalars(
        select(MessageHelp).where(MessageHelp.message_id.in_([message.id for message in messages])).order_by(MessageHelp.id)
    ).all()

    help_by_message: dict[int, list[dict[str, Any]]] = {}
    for help_row in helps:
        help_by_message.setdefault(help_row.message_id, []).append(_row(help_row, skip=("message_id",)))
    messages_by_quest: dict[int, list[dict[str, Any]]] = {}
    messages_by_chat: dict[int, list[dict[str, Any]]] = {}
    for message in messages:
        # The message sits inside its quest or chat, so neither id is repeated on it
        row = _row(message, skip=("quest_progress_id", "free_chat_id"))
        row["help"] = help_by_message.get(message.id, [])
        if message.quest_progress_id is not None:
            messages_by_quest.setdefault(message.quest_progress_id, []).append(row)
        else:
            messages_by_chat.setdefault(message.free_chat_id, []).append(row)
    for quest in quests:
        quest["messages"] = messages_by_quest.get(quest["id"], [])
    for chat in chats:
        chat["messages"] = messages_by_chat.get(chat["id"], [])


def _row(row: Any, skip: tuple[str, ...] = ()) -> dict[str, Any]:
    """Every column of the row except the hidden ones, as JSON values."""
    return {
        column.key: _plain(getattr(row, column.key))
        for column in inspect(type(row)).column_attrs
        if column.key not in HIDDEN_COLUMNS and column.key not in skip
    }


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        # SQLite returns naive datetimes in UTC; PostgreSQL returns them in the session's time zone
        aware = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return aware.astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value
