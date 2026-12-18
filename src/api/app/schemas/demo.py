from pydantic import BaseModel


class DemoAccountOut(BaseModel):
    """A demo player as the login page shows it. The email and the password stay on the server."""

    slug: str
    label: str
    character_name: str
    description: str


class DemoLoginRequest(BaseModel):
    slug: str
