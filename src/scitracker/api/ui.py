"""The website: static pages that talk to the REST API from the browser."""

from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"
TEMPLATES_DIR = STATIC_DIR / "templates"

# Page address -> file. Scripts and styles of the pages are served under /ui.
PAGES = {
    "/": "index.html",
    "/catalog": "catalog.html",
    "/publication": "publication.html",
    "/my": "my.html",
    "/analytics": "analytics.html",
    "/login": "login.html",
}

# Only the page's own scripts and styles run; nothing is inlined or loaded from elsewhere.
_PAGE_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}

router = APIRouter(include_in_schema=False)


def _page(file_name: str) -> Callable[[], FileResponse]:
    def serve() -> FileResponse:
        return FileResponse(TEMPLATES_DIR / file_name, headers=_PAGE_HEADERS)

    return serve


for _path, _file in PAGES.items():
    router.add_api_route(_path, _page(_file), methods=["GET"])


def mount_ui(app: FastAPI) -> None:
    app.include_router(router)
    app.mount("/ui/css", StaticFiles(directory=STATIC_DIR / "css"), name="ui-css")
    app.mount("/ui/js", StaticFiles(directory=STATIC_DIR / "js"), name="ui-js")
    app.mount("/ui/img", StaticFiles(directory=STATIC_DIR / "img"), name="ui-img")


@router.get("/favicon.ico")
def favicon() -> FileResponse:
    return FileResponse(STATIC_DIR / "img" / "favicon.svg", media_type="image/svg+xml")
