"""What the API accepts from outside: text and ids the database can hold.

PostgreSQL cannot store the character with number 0 or half of an emoji (a lone surrogate) in a text, and its integer columns end at
2147483647. Without these types such a request got as far as the database and answered 500.
tests/test_bad_input.py tries every endpoint of the app, so a new one cannot forget them.
"""

import re
import unicodedata
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, field_validator
from pydantic_core import PydanticCustomError

# The largest value of an INTEGER column in PostgreSQL
MAX_DB_INTEGER = 2**31 - 1


def _possible_id(value: int) -> int:
    # Ids count from 1, so 0 is an id no row has
    return value if 1 <= value <= MAX_DB_INTEGER else 0


# The id of a row, from the address or the body. One that no row can have is looked up as 0: the
# endpoint then gives its own "not found" answer, as for any other id that does not exist.
RowId = Annotated[int, AfterValidator(_possible_id)]


# NUL and lone surrogates
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def _unstorable(value: Any) -> bool:
    # A loop, not recursion: a deeply nested body must not end in a RecursionError
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, str) and _UNSTORABLE.search(item):
            return True
        if isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return False


# Letters and symbols that draw nothing: Hangul fillers and the empty Braille pattern
_BLANK_LOOKING = frozenset("\u115f\u1160\u3164\uffa0\u2800")


def require_visible(value: str, message: str) -> str:
    """A 422 with `message` when nothing in the value can be seen (spaces, zero-width characters)."""
    if not any(unicodedata.category(char)[0] in "LNPS" and char not in _BLANK_LOOKING for char in value):
        raise PydanticCustomError("invisible", message)
    return value


class RequestBody(BaseModel):
    """The parent of every request body. A character the database cannot store, in any field is a 422 for that field,
    before the endpoint runs: nothing is counted, stored or sent to the AI."""

    @field_validator("*", mode="before")
    @classmethod
    def _storable(cls, value: Any) -> Any:
        if _unstorable(value):
            raise PydanticCustomError(
                "nul_character", "Your text has a character that cannot be used. Type it again."
            )
        return value
