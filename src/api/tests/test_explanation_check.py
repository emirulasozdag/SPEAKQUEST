"""An explanation in the wrong language never reaches the player (engines/explanation.py)."""

import json
from pathlib import Path

import pytest

from app.content.exercise_bank import load_exercises
from app.engines.categories import SkillCategory
from app.engines.explanation import GENERAL_EXPLANATIONS, OWN_EXPLANATIONS, explanation_in, is_in_language
from app.models.player import EnglishLevel, ExplanationLanguage
from app.services.ai.retelling import review_retelling
from tests.ai_fakes import FakeAiClient, reply_json
from tests.test_dialogue_message import (  # noqa: F401  (fixtures)
    README_EXAMPLE,
    headers,
    interview,
    seeded,
    send,
    use_ai,
)
from tests.test_player_profile import PROFILE_URL, VALID_PROFILE

TR, EN = ExplanationLanguage.TR, ExplanationLanguage.EN
RUNS = Path(__file__).resolve().parents[3] / "docs" / "evaluation" / "runs"

# Real answers of Claude Haiku to players who had chosen Turkish
NOT_TURKISH = [
    "Questions with 'where' need 'do' before the subject: 'Where do you live?'",
    "'Leave' is irregular, so its past simple form is 'left', not 'leaved'.",
    "В вопросе сначала идёт вспомогательный глагол can, потом подлежащее I.",
    "Με το 'homework' χρησιμοποιούμε το 'do', όχι το 'make'.",
    "Após 'arrive' usa-se 'in' para cidades, não 'to'.",
    "Depois de 'interested' usamos 'in'.",
    "Question mit 'What' braucht 'do' vor dem Subjekt, hier also 'What do you do'.",
    "Með 'do a job' er sagt að vinna vinnu vel, ekki 'make a job'.",
    "Səhv: Bu sualda 'does' köməkçi feli lazımdır və 'open' əsas formada olmalıdır.",
    "'Depend'需要 'on' 而不是 'of'; 'depends on' は「〜次第だ」という意味です。",
    "Em soruda yardımcı fiil 'did' gerekir ve fiil 'leave' olarak kullanılır.",
    "Una domanda in İngilizce için yardımcı fiil gerekir: 'How long have you lived...'",
]
# Made up: Turkish letters or words inside a sentence that is not Turkish
ALMOST_TURKISH = [
    "Use 'I've got' to talk about possession.",
    "Use 'does' in questions with 'Ayşe'.",
    "In questions, yardımcı fiil comes before the subject.",
    "With Ayşe, we say 'has', not 'have'.",
    "In English, we use 'in' şehirler için.",
    "Use 'did' before the subject ve fiili yalın halde kullan.",
    "In questions, yardımcı fiil özneden önce gelir.",
]
# Made up: "use" and the examples are English, the sentence is not
PORTUGUESE = [
    "Para perguntas com 'you', usamos 'do'.",
    "Use 'on' para dias da semana.",
    "Use 'in' para cidades.",
    "Use 'did' para fazer perguntas no passado.",
    "Para o passado de 'go', use 'went'.",
]
TURKISH = [
    "Dün olduğu için fiil geçmiş zamanda olmalı: arrive → arrived.",
    "'Interested' sıfatından sonra doğru edat 'in'dir, 'on' değildir.",
    "I öznesiyle Present Simple fiilinde -s eklenmez.",
    "'He' ile fiil sonuna '-s' eklenir: studies.",
    "İNGİLİZCEDE EV ÖDEVİ İÇİN 'DO' KULLANILIR.",
    "Olumsuz soruda didn't, you'dan önce gelir. Daha resmî biçimi did you not tell olur.",
    "Did’den sonra fiilin yalın hâli kullanılır: ‘go’.",
]
ENGLISH = [
    "Use the past form of the verb for something that has finished.",
    "'See' is irregular: the past simple form is 'saw', not 'seed'.",
    "After 'interested' we use 'in'.",
    "Interested goes with in.",
    "Use 'in' for cities like Los Angeles.",
    "On foot means walking.",
    "Shake is irregular: shake, shook, shaken.",
]


@pytest.mark.parametrize("text", NOT_TURKISH + ALMOST_TURKISH)
def test_another_language_is_replaced_for_a_turkish_player(text):
    assert explanation_in(TR, text, SkillCategory.PAST_SIMPLE) == OWN_EXPLANATIONS[TR][SkillCategory.PAST_SIMPLE]


@pytest.mark.parametrize(("language", "texts"), [(TR, TURKISH), (EN, ENGLISH)])
def test_the_right_language_is_kept_word_for_word(language, texts):
    assert [explanation_in(language, text, SkillCategory.PREPOSITIONS) for text in texts] == texts


@pytest.mark.parametrize("text", [*TURKISH, *NOT_TURKISH[2:], *PORTUGUESE])
def test_another_language_is_replaced_for_a_player_who_chose_english(text):
    assert explanation_in(EN, text, SkillCategory.PREPOSITIONS) == OWN_EXPLANATIONS[EN][SkillCategory.PREPOSITIONS]


def test_the_ai_answers_of_the_evaluation_all_pass():
    """Every explanation the model gave there is Turkish: not one may be thrown away."""
    texts = {
        correction["explanation"]
        for path in RUNS.glob("*.json")
        for record in json.loads(path.read_text(encoding="utf-8"))["records"]
        for correction in record.get("corrections", [])
    }
    assert len(texts) > 200
    assert [text for text in texts if not is_in_language(text, TR)] == []


def test_the_explanations_written_by_hand_almost_all_pass():
    """700 exercises explained in both languages, full of English examples without quotes."""
    exercises = list(load_exercises().by_key.values())
    turkish = [e.explanation_tr for e in exercises if not is_in_language(e.explanation_tr, TR)]
    english = [e.explanation for e in exercises if not is_in_language(e.explanation, EN)]
    assert len(exercises) >= 700
    assert len(turkish) <= 7 and len(english) <= 7, (turkish, english)
    # And none of them is taken for the other language
    assert [e.explanation for e in exercises if is_in_language(e.explanation, TR)] == []
    assert [e.explanation_tr for e in exercises if is_in_language(e.explanation_tr, EN)] == []


def test_every_skill_has_our_own_sentence_in_the_right_language():
    for language in ExplanationLanguage:
        own = OWN_EXPLANATIONS[language]
        assert set(own) == set(SkillCategory)
        assert all(is_in_language(text, language) for text in [*own.values(), GENERAL_EXPLANATIONS[language]])


def past_mistake(explanation: str) -> str:
    error = {"category": "past_simple", "original": "I go", "corrected": "I went", "explanation": explanation}
    return reply_json(detected_errors=[error])


def test_a_quest_message_shows_and_stores_our_sentence(client, headers, interview, caplog):  # noqa: F811
    use_ai(past_mistake(NOT_TURKISH[2]))

    (correction,) = send(client, headers, README_EXAMPLE).json()["corrections"]

    ours = OWN_EXPLANATIONS[TR][SkillCategory.PAST_SIMPLE]
    assert (correction["corrected"], correction["explanation"]) == ("I went", ours)
    (stored,) = client.get("/api/learning/errors", headers=headers).json()["errors"]
    assert stored["explanation"] == ours
    assert "ai explained in another language wanted=tr category=past_simple" in caplog.text
    assert NOT_TURKISH[2] not in caplog.text and README_EXAMPLE not in caplog.text


def test_a_player_who_chose_english_gets_an_english_sentence(client, headers, interview):  # noqa: F811
    client.put(PROFILE_URL, json={**VALID_PROFILE, "explanation_language": "en"}, headers=headers)
    use_ai(past_mistake(TURKISH[0]))

    (correction,) = send(client, headers, README_EXAMPLE).json()["corrections"]

    assert correction["explanation"] == OWN_EXPLANATIONS[EN][SkillCategory.PAST_SIMPLE]


def test_the_reading_corner_has_a_general_sentence():
    fixed = {"original": "She work", "corrected": "She works"}
    corrections = [fixed | {"explanation": NOT_TURKISH[4]}, fixed | {"explanation": TURKISH[3]}]
    reply = json.dumps({"match": "yes", "comment": "Well done!", "corrections": corrections})

    result = review_retelling(FakeAiClient(reply), "T", ("P.",), "She work here.", EnglishLevel.A2, TR)

    assert [c.explanation for c in result.review.corrections] == [GENERAL_EXPLANATIONS[TR], TURKISH[3]]
