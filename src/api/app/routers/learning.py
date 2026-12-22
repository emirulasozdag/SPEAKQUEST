from datetime import tzinfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.days import today_in
from app.core.dependencies import get_current_user, player_time_zone
from app.engines.categories import SkillCategory
from app.engines.learning import score_bands
from app.models.player import EnglishLevel
from app.models.user import User
from app.schemas.learning import (
    LanguageErrorOut,
    LanguageErrorsOut,
    LearningTargetOut,
    QuestWordsOut,
    RecommendationsOut,
    ReviewAnswerIn,
    ReviewAnswerOut,
    ReviewDeckOut,
    RuleCardOut,
    RulesOut,
    ScoreBandOut,
    SkillScoreOut,
    SkillsOut,
    TimelineOut,
    TimelinePointOut,
    TimelineScoreOut,
    WordsOut,
)
from app.schemas.request import MAX_DB_INTEGER, RowId
from app.services import learning as learning_service
from app.services import review as review_service
from app.services.players import get_profile

router = APIRouter(prefix="/learning", tags=["learning"])

MAX_ERRORS_PAGE = 100


@router.get("/errors", response_model=LanguageErrorsOut)
def language_errors(
    category: SkillCategory | None = None,
    limit: int = Query(20, ge=1, le=MAX_ERRORS_PAGE),
    offset: int = Query(0, ge=0, le=MAX_DB_INTEGER),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LanguageErrorsOut:
    """The logged-in player's mistakes, newest first, optionally of one category."""
    entries, total = learning_service.get_errors(db, current_user.id, category, limit, offset)
    return LanguageErrorsOut(
        errors=[
            LanguageErrorOut(
                id=entry.error.id,
                category=entry.error.category,
                original=entry.error.original,
                corrected=entry.error.corrected,
                explanation=entry.error.explanation,
                explanation_language=entry.error.explanation_language,
                created_at=entry.error.created_at,
                quest_id=entry.quest_id,
                quest_title=entry.quest_title,
            )
            for entry in entries
        ],
        total=total,
    )


@router.get("/skills", response_model=SkillsOut)
def skills(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SkillsOut:
    """A 0-100 score for every skill, what the scores mean and the skills with a repeated mistake.

    A new player gets every skill at its starting score (from the level test when they took it)
    with status "not_practised".
    """
    scores = learning_service.get_skill_scores(db, current_user.id)
    repeated = sorted((s for s in scores.values() if s.repeated), key=lambda s: -s.recent_mistakes)
    return SkillsOut(
        skills=[SkillScoreOut.from_score(score) for score in scores.values()],
        bands=[ScoreBandOut.from_band(band) for band in score_bands()],
        repeated_mistakes=[s.category for s in repeated],
    )


@router.get("/recommendations", response_model=RecommendationsOut)
def recommendations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecommendationsOut:
    """The skill the next quest should practise, and why. 404 without a character, because the
    choice depends on the player's English level."""
    profile = get_profile(db, current_user.id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Create your character first.")
    ranking = learning_service.get_learning_targets(db, current_user.id, EnglishLevel(profile.english_level))
    mistakes = learning_service.load_last_mistakes(db, current_user.id)
    out = [LearningTargetOut.from_target(target, mistakes.get(target.category)) for target in ranking]
    return RecommendationsOut(target=out[0], ranking=out)


@router.get("/timeline", response_model=TimelineOut)
def timeline(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    zone: tzinfo = Depends(player_time_zone),
) -> TimelineOut:
    """Each skill's score at the end of every day the player practised, for the progress chart."""
    return TimelineOut(
        points=[
            TimelinePointOut(
                day=point.day,
                scores=[TimelineScoreOut(category=category, score=score) for category, score in point.scores.items()],
            )
            for point in learning_service.get_timeline(db, current_user.id, zone)
        ]
    )


# --- Review deck, My words and rule cards (#121) ----------------------------------------------


@router.get("/review", response_model=ReviewDeckOut)
def review_deck(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    zone: tzinfo = Depends(player_time_zone),
) -> ReviewDeckOut:
    """Today's review cards from the player's own mistakes (engines/review.py). "Today" is the
    player's own day, from the browser's time zone."""
    return ReviewDeckOut.from_deck(review_service.get_deck(db, current_user.id, today_in(zone)))


@router.post("/review/{error_id}/answer", response_model=ReviewAnswerOut)
def answer_review_card(
    error_id: RowId,
    body: ReviewAnswerIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    zone: tzinfo = Depends(player_time_zone),
) -> ReviewAnswerOut:
    """Check the answer to a card of today's deck and schedule its next review. 404 for a mistake
    that is not the player's or cannot be a card, 409 for a card that is not in today's deck."""
    try:
        result = review_service.answer_card(db, current_user.id, error_id, body.answer, today_in(zone))
    except review_service.CardNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This review card does not exist.") from None
    except review_service.CardNotToday:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This card is not in today's review. Refresh the page to see the cards for today.",
        ) from None
    mistake = result.mistake
    return ReviewAnswerOut(
        correct=result.correct,
        category=mistake.category,
        original=mistake.original,
        corrected=mistake.corrected,
        corrected_sentence=result.corrected_sentence,
        explanation=mistake.explanation,
        explanation_language=mistake.explanation_language,
        streak=result.state.streak,
        learned=result.state.learned,
        due_on=result.state.due_on,
        left_today=result.left_today,
    )


@router.get("/words", response_model=WordsOut)
def my_words(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WordsOut:
    """The London notes of every quest the player has started, for "My words" in the journal."""
    return WordsOut(
        quests=[
            QuestWordsOut(
                quest_id=item.quest_id,
                quest_title=item.quest_title,
                chapter=item.chapter,
                chapter_title=item.chapter_title,
                location_name=item.location_name,
                notes=item.notes,
            )
            for item in review_service.get_words(db, current_user.id)
        ]
    )


@router.get("/rules", response_model=RulesOut)
def rules(current_user: User = Depends(get_current_user)) -> RulesOut:
    """A short rule with two examples for every skill (app/content/rules.json)."""
    return RulesOut(rules=[RuleCardOut.model_validate(rule.model_dump()) for rule in review_service.rule_cards()])
