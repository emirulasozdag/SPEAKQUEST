from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel

from app.content.exercise_bank import ChoiceExercise, Exercise, GapExercise, MatchExercise, OrderExercise
from app.core.days import UTC
from app.engines.categories import SkillCategory
from app.engines.exercises import (
    ROUND_SIZE,
    ExerciseType,
    MatchKind,
    chosen_partners,
    same_words,
    shown_options,
    shown_words,
)
from app.engines.review import find_mistake, utf16_span
from app.models.exercise import ExerciseAnswer, RoundStatus
from app.models.player import EnglishLevel, ExplanationLanguage
from app.schemas.request import RequestBody
from app.services.exercises import CHART_ROUNDS, ExerciseOptions, FinishedRound, History, RoundItem, RoundView

# SQLite returns the stored UTC times without a zone; a browser would read them as its own time
UtcTime = Annotated[datetime, AfterValidator(lambda moment: moment if moment.tzinfo else moment.replace(tzinfo=UTC))]


class ExerciseLevelOut(BaseModel):
    level: EnglishLevel
    total: int
    # Answered at least once; answered right the last time
    tried: int
    known: int


class ExerciseSkillOut(BaseModel):
    category: SkillCategory
    levels: list[ExerciseLevelOut]


class ExerciseOptionsOut(BaseModel):
    """What the player can practise. A skill whose exercises are not written yet is not listed."""

    skills: list[ExerciseSkillOut]
    suggested_category: SkillCategory
    suggested_level: EnglishLevel
    open_round_id: int | None
    round_size: int = ROUND_SIZE

    @classmethod
    def of(cls, options: ExerciseOptions) -> "ExerciseOptionsOut":
        return cls(
            skills=[
                ExerciseSkillOut(
                    category=skill.category,
                    levels=[
                        ExerciseLevelOut(level=level.level, total=level.total, tried=level.tried, known=level.known)
                        for level in skill.levels
                    ],
                )
                for skill in options.skills
            ],
            suggested_category=options.suggested_category,
            suggested_level=options.suggested_level,
            open_round_id=options.open_round_id,
        )


class StartRoundRequest(RequestBody):
    # null: the suggested one
    category: SkillCategory | None = None
    level: EnglishLevel | None = None
    # Only exercises the player got wrong the last time; null above is then where most of them are
    mistakes: bool = False


class ExerciseAnswerIn(RequestBody):
    exercise_id: str
    # The option, the missing words, the words in order, the corrected words, or the partners of the
    # items in their order with " / " between them. Its length is checked in the service, so a too
    # long answer gets a message the player can use.
    answer: str


class PairResultOut(BaseModel):
    item: str
    # The right one, and the one the player chose
    partner: str
    chosen: str | None
    correct: bool


class ExerciseResultOut(BaseModel):
    """Sent only for an exercise the player has answered: it holds the right answer."""

    correct: bool
    answer: str
    right_answer: str
    # The whole sentence, with the right words in it
    right_sentence: str
    # order, answered right: the player's own order as a sentence. An exercise can have several, each
    # with its own commas, which the words the player sent do not have
    player_sentence: str | None = None
    # match: every pair, in the order of the items
    pairs: list[PairResultOut] = []
    explanation: str
    explanation_language: ExplanationLanguage


class ExerciseOut(BaseModel):
    """One exercise as the page shows it. Only `result` says anything about the right answer."""

    id: str
    type: ExerciseType
    # With "___" where words are missing; null when the words have to be put in order
    sentence: str | None = None
    # choice
    options: list[str] = []
    # gap: what to write, such as "(not / work)"
    hint: str | None = None
    # order: the words mixed up, and the mark at the end of the sentence
    words: list[str] = []
    end_mark: str | None = None
    # fix: the wrong words in the sentence, and where they are in it (start, end, in UTF-16 code
    # units as JavaScript counts), found by the same rule as the answer check: a search on the page
    # could find "is" inside "This"
    mistake: str | None = None
    mark_start: int | None = None
    mark_end: int | None = None
    # match: what the pairs are, the items, and their partners mixed up
    kind: MatchKind | None = None
    items: list[str] = []
    partners: list[str] = []
    result: ExerciseResultOut | None = None

    @classmethod
    def of(cls, shuffle_key: str, item: RoundItem, language: ExplanationLanguage) -> "ExerciseOut":
        exercise = item.exercise
        out = cls(id=exercise.id, type=exercise.type)
        if isinstance(exercise, OrderExercise):
            words, out.end_mark = exercise.words
            out.words = shown_words(shuffle_key, exercise.id, words, [exercise.answer, *exercise.also])
        elif isinstance(exercise, MatchExercise):
            out.kind, out.items = exercise.kind, exercise.items
            # Any order, also the right one: "never the right one" would be a hint
            out.partners = shown_options(shuffle_key, exercise.id, exercise.partners)
        else:
            out.sentence = exercise.sentence
            if isinstance(exercise, ChoiceExercise):
                out.options = shown_options(shuffle_key, exercise.id, exercise.options)
            elif isinstance(exercise, GapExercise):
                out.hint = exercise.hint
            else:
                out.mistake = exercise.mistake
                # The content check makes sure that the words are there, and only once
                found = find_mistake(exercise.sentence, exercise.mistake)
                out.mark_start, out.mark_end = utf16_span(exercise.sentence, found)
        if item.answer is not None:
            out.result = _result(exercise, item.answer, language)
        return out


def _result(exercise: Exercise, answer: ExerciseAnswer, language: ExplanationLanguage) -> ExerciseResultOut:
    turkish = language == ExplanationLanguage.TR
    ordered = exercise.sentences if isinstance(exercise, OrderExercise) else []
    return ExerciseResultOut(
        correct=answer.correct,
        answer=answer.answer,
        right_answer=exercise.answer,
        right_sentence=exercise.solution,
        player_sentence=next((sentence for sentence in ordered if same_words(answer.answer, [sentence])), None),
        pairs=_pairs(exercise, answer.answer) if isinstance(exercise, MatchExercise) else [],
        explanation=exercise.explanation_tr if turkish else exercise.explanation,
        explanation_language=language,
    )


def _pairs(exercise: MatchExercise, answer: str) -> list[PairResultOut]:
    chosen = chosen_partners(answer, exercise.partners)
    return [
        PairResultOut(item=pair.item, partner=pair.partner, chosen=own, correct=own == pair.partner)
        for pair, own in zip(exercise.pairs, chosen, strict=True)
    ]


class PlayedOut(BaseModel):
    total: int
    answered: int
    correct: int


class RoundOut(BaseModel):
    id: int
    category: SkillCategory
    level: EnglishLevel
    status: RoundStatus
    total: int
    answered: int
    correct: int
    # Questions of the round that were changed or taken out since, and are not in it any more
    left_out: int
    # The numbers above without that change: as the round was played, for the history
    played: PlayedOut
    started_at: UtcTime
    # null while it is open
    finished_at: UtcTime | None
    exercises: list[ExerciseOut]

    @classmethod
    def of(cls, view: RoundView) -> "RoundOut":
        answers = [item.answer for item in view.items if item.answer is not None]
        return cls(
            id=view.round.id,
            category=view.round.category,
            level=view.round.level,
            status=view.status,
            total=len(view.items),
            answered=len(answers),
            correct=sum(answer.correct for answer in answers),
            left_out=view.left_out,
            played=PlayedOut(
                total=len(view.round.exercise_ids),
                answered=len(view.answers),
                correct=sum(answer.correct for answer in view.answers),
            ),
            started_at=view.round.started_at,
            finished_at=view.finished_at,
            exercises=[ExerciseOut.of(view.round.shuffle_key, item, view.explanation_language) for item in view.items],
        )


class FinishedRoundOut(BaseModel):
    """A finished round in the history. The numbers are those of the day it was played."""

    id: int
    category: SkillCategory
    level: EnglishLevel
    total: int
    answered: int
    correct: int
    finished_at: UtcTime

    @classmethod
    def of(cls, finished: FinishedRound) -> "FinishedRoundOut":
        return cls(**vars(finished))


class RoundHistoryOut(BaseModel):
    rounds: list[FinishedRoundOut]
    # Every finished round, also those on the other pages
    total: int
    # Those that come after this page
    older: int

    @classmethod
    def of(cls, history: History) -> "RoundHistoryOut":
        rounds = [FinishedRoundOut.of(finished) for finished in history.rounds]
        return cls(rounds=rounds, total=history.total, older=history.older)


class SkillRoundsOut(BaseModel):
    category: SkillCategory
    # The oldest first; rounds without an answer are not in it
    rounds: list[FinishedRoundOut]


class ExerciseProgressOut(BaseModel):
    skills: list[SkillRoundsOut]
    # The most rounds a skill has here
    rounds_shown: int = CHART_ROUNDS

    @classmethod
    def of(cls, points: dict[SkillCategory, list[FinishedRound]]) -> "ExerciseProgressOut":
        return cls(
            skills=[
                SkillRoundsOut(category=category, rounds=[FinishedRoundOut.of(finished) for finished in rounds])
                for category, rounds in points.items()
            ]
        )
