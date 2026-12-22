from pydantic import BaseModel

from app.schemas.request import RequestBody


class DemoAccountOut(BaseModel):
    """A demo player as the login page shows it. The email and the password stay on the server."""

    slug: str
    label: str
    character_name: str
    description: str


class DemoLoginRequest(RequestBody):
    slug: str
