"""Serves the frontend (pages, scripts, styles, images) so an update never mixes old and new files (#115).

StaticFiles sends an ETag and Last-Modified but no Cache-Control. Without it a browser may reuse a
file from its cache for a while without asking the server at all, so after an update it can load
the new dialogue.js with the old dialogue.html and the page breaks. "no-cache" does not turn the
cache off: the browser asks every time, and an unchanged file costs only a 304 with no body.
"""

import os

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

FRONTEND_CACHE_CONTROL = "no-cache"


class FrontendFiles(StaticFiles):
    def file_response(
        self,
        full_path: str | os.PathLike[str],
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers.setdefault("Cache-Control", FRONTEND_CACHE_CONTROL)
        return response
