from pathlib import Path, PurePosixPath

from fastapi import FastAPI
from starlette._utils import get_route_path
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles
from starlette.types import Receive, Scope, Send


def install_frontend(app: FastAPI, directory: Path, *, api_prefix: str) -> None:
    files = StaticFiles(directory=directory)
    api_not_found = app.router.default
    reserved = {"/api", api_prefix} - {""}

    # Only handle unmatched requests. Existing API routes keep their redirects and 405s.
    async def serve(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"GET", "HEAD"}:
            await api_not_found(scope, receive, send)
            return
        route = get_route_path(scope)
        if any(route == prefix or route.startswith(prefix + "/") for prefix in reserved):
            await api_not_found(scope, receive, send)
            return

        asset = route.startswith("/assets/")
        path = "index.html" if route == "/" else files.get_path(scope)
        try:
            response = await files.get_response(path, scope)
        except HTTPException as error:
            if error.status_code != 404 or asset or route == "/assets" or PurePosixPath(route).suffix:
                raise
            response = await files.get_response("index.html", scope)

        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if asset else "no-cache"
        response.headers["X-Robots-Tag"] = "noindex"
        await response(scope, receive, send)

    app.router.default = serve
