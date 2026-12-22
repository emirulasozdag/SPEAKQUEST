"""Whether a message has a preposition at all (#172).

The AI says which skills the player used correctly, and now and then it names prepositions for a
message that has none ("I arrive two days ago."). This module is the check on that claim. It is a pure
function over the text.

It can only take a credit away, so it does that only when it is sure: every word that can be a
preposition counts as one. It does not tell the "to" of a verb (to eat) from a preposition, nor "up"
in "wake up" from "up the stairs"; there the AI's answer stands.
"""

import re
import unicodedata

PREPOSITIONS = frozenset(
    """
    about above across after against along alongside amid among amongst around as at before behind below
    beneath beside besides between beyond by despite down during except for from in inside into like near
    of off on onto opposite out outside over past per round since than through throughout till to toward
    towards under underneath unlike until up upon via with within without
    """.split()
)
# "but" is left out: in "everyone but me" it is a preposition, everywhere else it joins sentences

_WORD = re.compile(r"[a-z]+(?:'[a-z]+)*")
# Phrases in which such a word is no preposition
_NOT_PREPOSITIONS = re.compile(
    r"""
    \b lots?\ of \b                                 # an amount, as in the prompt's CORRECT_USE_GUIDE
    |                                               # the verb: I like tea, would you like, I don't like
    \b (?: i | you | we | they | to | would | \w+'d | \w+n't | (?:do|does|did|would)\ not )
    \ (?: (?:also|always|just|only|really|still)\  )?
    like \b
    """,
    re.VERBOSE,
)


def _plain(text: str) -> str:
    """Small letters without accents. A Turkish keyboard writes "In" as "İn" and "with" as "wıth"."""
    letters = unicodedata.normalize("NFKD", text.replace("ı", "i").replace("’", "'"))
    return "".join(letter for letter in letters if not unicodedata.combining(letter)).casefold()


def has_preposition(text: str) -> bool:
    words = " ".join(_WORD.findall(_plain(text)))
    return not PREPOSITIONS.isdisjoint(_NOT_PREPOSITIONS.sub(" ", words).split())
