"""Keeps the explanation of a mistake in the language the player chose (#133).

The AI is asked for Turkish or English, but now and then a model answers in another language: Claude
Haiku explained Turkish players' mistakes in Russian, Portuguese or Greek for a while, and then stopped.
Nothing in the prompt can promise it will not happen again, so the language is checked here and an
explanation in the wrong one is replaced by a short sentence of our own about the same skill. The
correction itself ("I go" -> "I went") always stays.

These are pure functions over the text. The check looks for signs of the right language and does not name
the wrong one. When it is unfair to a good sentence, the player still reads a true one.
"""

import re

from app.engines.categories import SkillCategory
from app.models.player import ExplanationLanguage

OWN_EXPLANATIONS = {
    ExplanationLanguage.TR: {
        SkillCategory.PRESENT_SIMPLE: (
            "Alışkanlıklar ve genel gerçekler için Present Simple kullanılır. Olumlu cümlede he, she ve it ile çoğu "
            "fiil -s alır; be fiili is, have fiili has olur."
        ),
        SkillCategory.PAST_SIMPLE: (
            "Geçmişte bitmiş olaylar için Past Simple kullanılır; did ve didn't ile fiil yalın kalır."
        ),
        SkillCategory.QUESTION_FORMATION: "Çoğu soruda yardımcı fiil özneden önce gelir: Do you live here?",
        SkillCategory.PREPOSITIONS: (
            "Edatlar birlikte kullanıldıkları kelimeye göre değişir; bu kalıbı düzeltilmiş hâliyle öğren."
        ),
        SkillCategory.VOCABULARY_USAGE: (
            "İngilizcede bu anlam için başka bir kelime ya da kalıp kullanılır; düzeltilmiş hâlini bir bütün olarak öğren."
        ),
    },
    ExplanationLanguage.EN: {
        SkillCategory.PRESENT_SIMPLE: (
            "Use the Present Simple for habits and facts. In positive sentences most verbs take -s after he, she or it; "
            "be becomes is, and have becomes has."
        ),
        SkillCategory.PAST_SIMPLE: (
            "Use the Past Simple for actions that finished in the past. The verb after did or didn't is in the base form."
        ),
        SkillCategory.QUESTION_FORMATION: "In most questions the helper verb comes before the subject: Do you live here?",
        SkillCategory.PREPOSITIONS: "The preposition depends on the word it goes with; learn this phrase as a whole.",
        SkillCategory.VOCABULARY_USAGE: (
            "English uses another word or phrase for this meaning; learn the corrected phrase as a whole."
        ),
    },
}

GENERAL_EXPLANATIONS = {
    ExplanationLanguage.TR: "İngilizcede burada düzeltilmiş biçim kullanılır.",
    ExplanationLanguage.EN: "In English we use the corrected form here.",
}

# Quoted words are examples, in English whatever the language of the explanation. A short form loses its
# apostrophe first, so that it is not read as a quote ("I've" is one word and not the Turkish "ve"), and
# neither is the one before a Turkish ending ("did'den sonra")
_SHORT_FORM = re.compile(r"(?<=[a-z])'(?=(?:t|s|re|ve|ll|d|m)\b)")
_QUOTED = re.compile(r"(?<![^\W\d_])'[^']*'|\"[^\"]*\"")
_QUOTE_MARKS = str.maketrans("‘’“”«»", "''\"\"\"\"")
_WORD = re.compile(r"[^\W\d_]+")

_ENGLISH_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyzé")
_LETTERS = {
    ExplanationLanguage.EN: _ENGLISH_LETTERS,
    ExplanationLanguage.TR: _ENGLISH_LETTERS | frozenset("çğıöşüâîû"),
}

# The signs of each language: small words and the words a grammar explanation is made of. Words that
# another language also has are left out (Turkish "de" and "o" are Portuguese too).
_TURKISH_LETTERS = frozenset("ğış")
_TURKISH_WORDS = frozenset(
    (
        "bir bu değil denir gelir gelmeli gibi göre hali ile ise için olmalı olur olarak soru sonra ve veya yani yerine "
        "zaman önce"
    ).split()
)
_TURKISH_STEMS = ("anlam", "cümle", "demek", "edat", "eklen", "fiil", "gerek", "kelime", "kullan", "özne")
# Words that explain grammar in English and are hardly ever the example itself, so one of them in a Turkish
# sentence means that the AI mixed the two
_ENGLISH_TEACHING_WORDS = frozenset(
    """
    becomes correct describe describes ending ends english expression finished form forms habit habits irregular means
    must needs noun phrase plural preposition question questions regular rule say sentence sentences should singular
    subject takes use uses usually verb verbs word words
    """.split()
)
# Good signs of an English sentence too, but a Turkish one names them without quotes ("on kullanılır")
_ENGLISH_WORDS = _ENGLISH_TEACHING_WORDS | frozenset(
    """
    about action actions add after always and another are at because become before both but by come comes fact facts for
    from give go goes has here how if in instead into is it its just like mean more most need never not of on only or
    past people person place so something take talk than that the their then there these they thing things this time to
    used way we what when where which who with without work you your
    """.split()
)
# Neither Turkish nor English has them, and they give away a half-Turkish sentence ("Em soruda yardımcı
# fiil gerekir")
_FOREIGN_WORDS = frozenset(
    """
    antes auf aus beim bei cuando com con das dem depois des después dla dopo du eine einen em est et för het ist je
    les lub med mit muss na nach nel niet nos nur oder og os pour quando que questo se sem ser sich sie sin sobre sont
    sowie um uma una und usamos usar vor voor wenn wird você wir zu
    """.split()
)
# These mean something in Turkish (money, hand, says, also)
_FOREIGN_IN_ENGLISH = _FOREIGN_WORDS | frozenset("al da de del der di el en il la le ne para per un van".split())
ENGLISH_WORDS_NEEDED = 2


def _words(text: str) -> list[str]:
    # The capital "İ" would become two characters in small letters
    plain = text.replace("İ", "i").translate(_QUOTE_MARKS).lower()
    return _WORD.findall(_QUOTED.sub(" ", _SHORT_FORM.sub("", plain)))


def _is_turkish_word(word: str) -> bool:
    return word in _TURKISH_WORDS or word.startswith(_TURKISH_STEMS) or not _TURKISH_LETTERS.isdisjoint(word)


def is_in_language(text: str, language: ExplanationLanguage) -> bool:
    """Whether the words outside the quotes show this language and no other one."""
    words = _words(text)
    if not _LETTERS[language].issuperset("".join(words)):
        return False
    turkish = any(map(_is_turkish_word, words))
    if language is ExplanationLanguage.TR:
        return turkish and (_FOREIGN_WORDS | _ENGLISH_TEACHING_WORDS).isdisjoint(words)
    english = sum(word in _ENGLISH_WORDS for word in words)
    return english >= ENGLISH_WORDS_NEEDED and not turkish and _FOREIGN_IN_ENGLISH.isdisjoint(words)


def explanation_in(language: ExplanationLanguage, explanation: str, category: SkillCategory | None = None) -> str:
    """The AI's explanation, or our own sentence when it is in another language: about the skill, or a
    general one for a correction without a category (the reading corner)."""
    if is_in_language(explanation, language):
        return explanation
    return OWN_EXPLANATIONS[language][category] if category else GENERAL_EXPLANATIONS[language]
