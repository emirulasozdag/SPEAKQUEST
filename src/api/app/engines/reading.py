"""The rules of the reading corner (#188) that need neither the texts nor the database.

Pure functions: how a paragraph is cut into sentences, and what counts as a word.
"""

import re

# The longest answer there is: a sentence of the text (reading_answers.answer)
ANSWER_MAX_CHARS = 300

# A text counts for the badge when this share of its questions is right: choosing without reading
# does not get there
UNDERSTOOD_PERCENT = 70

# What the player writes about a text in their own words
RETELLING_MIN_WORDS = 5
RETELLING_MAX_CHARS = 500

# A sentence ends at its mark, also when a closing quote or bracket follows it. What comes next has
# to look like a beginning, so "10.04" and "a.m. and" stay whole.
_SENTENCE_END = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"')]))\s+(?=[A-Z0-9£\"'(])")


def sentences_of(paragraph: str) -> list[str]:
    return _SENTENCE_END.split(paragraph)


def is_understood(correct: int, total: int) -> bool:
    return total > 0 and correct * 100 >= UNDERSTOOD_PERCENT * total


def count_words(text: str) -> int:
    """Words as a reader counts them: a dash between two spaces is not one."""
    return sum(any(char.isalnum() for char in part) for part in text.split())


def has_word(sentence: str, word: str) -> bool:
    """Whether the sentence has the word or phrase as a whole: "last" is not in "blast"."""
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", sentence) is not None
