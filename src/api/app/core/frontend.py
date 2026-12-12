"""Serves the frontend (pages, scripts, styles, images) so an update never mixes old and new files (#115).

StaticFiles sends an ETag and Last-Modified but no Cache-Control. Without it a browser may reuse a
file from its cache for a while without asking the server at all, so after an update it can load
the new dialogue.js with the old dialogue.html and the page breaks. "no-cache" does not turn the
cache off: the browser asks every time, and an unchanged file costs only a 304 with no body.

An unknown page gets the frontend's own 404.html (StaticFiles does that in html mode), with the game's
menu and a way back (#118). Unknown /api/ addresses keep the API's JSON 404.
"""

from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

FRONTEND_CACHE_CONTROL = "no-cache"


class FrontendFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        # The frontend is mounted at "/", so an API address no router knows also ends up here.
        # StaticFiles builds `path` with the system's separator, which is "\\" on Windows.
        address = path.replace("\\", "/")
        if address == "api" or address.startswith("api/"):
            raise HTTPException(status_code=404)
        # Every answer from here (a file, a 304, the 404 page) is revalidated
        response = await super().get_response(path, scope)
        response.headers.setdefault("Cache-Control", FRONTEND_CACHE_CONTROL)
        return response
