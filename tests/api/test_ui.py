import re

import pytest
from fastapi.testclient import TestClient

from scitracker.api.ui import PAGES, STATIC_DIR, TEMPLATES_DIR


@pytest.mark.parametrize("path", list(PAGES))
def test_every_page_is_served_with_a_strict_content_security_policy(
    client: TestClient, path: str
) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    policy = response.headers["content-security-policy"]
    assert "default-src 'none'" in policy
    assert "script-src 'self'" in policy
    assert "unsafe-inline" not in policy
    assert "frame-ancestors 'none'" in policy
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("file_name", sorted(set(PAGES.values())))
def test_pages_load_only_their_own_files_and_have_no_inline_code(file_name: str) -> None:
    html = (TEMPLATES_DIR / file_name).read_text(encoding="utf-8")
    assert "<html lang=" in html
    assert "<title>" in html
    assert re.search(r"<script(?![^>]*\bsrc=)", html) is None  # no inline script
    assert " style=" not in html  # the policy forbids inline styles
    assert re.search(r"\son[a-z]+=", html) is None  # no inline event handlers
    for reference in re.findall(r'(?:src|href)="(/ui/[^"]+)"', html):
        assert (STATIC_DIR / reference.removeprefix("/ui/")).is_file(), reference


def test_assets_are_served_with_the_right_types(client: TestClient) -> None:
    script = client.get("/ui/js/common.js")
    style = client.get("/ui/css/site.css")
    assert script.status_code == style.status_code == 200
    assert "javascript" in script.headers["content-type"]
    assert style.headers["content-type"].startswith("text/css")
    assert client.get("/ui/js/missing.js").status_code == 404


def test_the_site_is_not_part_of_the_api_description(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert not set(PAGES) & set(paths)
    assert not any(path.startswith("/ui") for path in paths)
    assert "/api/v1/reading-list/{item_id}" in paths  # the API the site uses is documented


def test_scripts_never_put_server_data_into_the_page_as_html() -> None:
    dangerous = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(")
    scripts = sorted(STATIC_DIR.glob("js/*.js"))
    assert scripts, "no scripts found"
    for script in scripts:
        text = script.read_text(encoding="utf-8")
        for token in dangerous:
            assert token not in text, f"{script.name}: {token}"
        assert 'setAttribute("style"' not in text, script.name  # blocked by the policy anyway


def test_favicon_is_served(client: TestClient) -> None:
    for path in ("/favicon.ico", "/ui/img/favicon.svg"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("image/svg+xml")
