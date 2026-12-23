"""Whether a message asks anything at all.

The AI now and then praises question forming in a message that asks nothing. As in prepositions.py,
this can only take a credit away, so anything that may be a question counts as one: players often
leave the question mark out.
"""

import re

_QUESTION = re.compile(
    r"""
    \?
    | (?: ^ | [.,;:!] ) \s*
      (?: (?:and|but|so|or|sorry|hello|hi|hey) \s+ )?
      (?: who|what|where|when|why|how|which|whose|is|are|am|was|were|do|does|did|can|could|will|would
        |shall|should|may|might|have|has|had )
      (?: n't | 's | 're | 'd )? \b
    | \b (?: do|does|did|can|could|will|would|shall|should|may|are|is|am|was|were|have|has )
      (?: n't )? \s+ (?: i|you|we|they|he|she|it|there|your ) \b
    | \b (?: who|what|where|when|why|how|which ) (?: 's | 're | \s+ (?: is|are|am|was|were|do|does|did|can|could|will|would ) ) \b
    """,
    re.VERBOSE | re.IGNORECASE,
)


def has_question(text: str) -> bool:
    return bool(_QUESTION.search(text.replace("’", "'")))
