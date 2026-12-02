"""One user's whole journey through the public API only, nothing created behind its back.

Publications are the single exception: in production the collector brings them in, here a
stored publication stands in for it.
"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from scitracker.domain.publication import Author, Publication
from scitracker.storage.repositories import SqlPublicationRepository
from tests.api.helpers import PASSWORD, FakeClock

API = "/api/v1"
PROBLEM = "urn:scitracker:problem:"


def sign_up(client: TestClient, email: str) -> dict[str, str]:
    registered = client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    assert registered.status_code == 201
    login = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_register_collect_read_and_finish_a_publication(
    client: TestClient, session: Session, clock: FakeClock
) -> None:
    SqlPublicationRepository(session).add(
        Publication(
            title="Attention Is All You Need",
            authors=[Author(name="Ashish Vaswani")],
            doi="10.5555/e2e-attention",
        )
    )

    # 1. Registration and login.
    headers = sign_up(client, "e2e@example.com")
    assert client.get(f"{API}/me", headers=headers).json()["email"] == "e2e@example.com"

    # 2. Finding a publication with the server-side search.
    found = client.get(f"{API}/publications", params={"q": "attention"}).json()["items"]
    assert [p["title"] for p in found] == ["Attention Is All You Need"]
    body = {"publication_id": found[0]["id"]}

    # 3. The key operation: add it (twice, the second request changes nothing).
    first = client.post(f"{API}/reading-list", json=body, headers=headers)
    again = client.post(f"{API}/reading-list", json=body, headers=headers)
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json() == again.json()
    item_id = first.json()["id"]
    item_url = f"{API}/reading-list/{item_id}"

    # 4. Skipping a status is refused, going step by step works.
    skipped = client.patch(item_url, json={"status": "done"}, headers=headers)
    assert skipped.status_code == 409
    assert skipped.json()["type"] == f"{PROBLEM}invalid-status-transition"
    clock.advance(days=1)
    assert client.patch(item_url, json={"status": "reading"}, headers=headers).status_code == 200
    clock.advance(days=1)
    done = client.patch(item_url, json={"status": "done"}, headers=headers).json()
    assert done["status"] == "done"
    clock.advance(days=1)
    repeated = client.patch(item_url, json={"status": "done"}, headers=headers).json()
    assert repeated["finished_at"] == done["finished_at"]  # the repeated request changed nothing

    # 5. The result: list, history and a note.
    listed = client.get(f"{API}/reading-list", params={"status": "done"}, headers=headers).json()
    assert [i["id"] for i in listed["items"]] == [item_id]
    history = client.get(f"{item_url}/history", headers=headers).json()
    assert [(h["from_status"], h["to_status"]) for h in history] == [
        ("to_read", "reading"),
        ("reading", "done"),
    ]
    note = client.post(f"{item_url}/notes", json={"text": "Read twice"}, headers=headers)
    assert note.status_code == 201

    # 6. Someone else sees none of it; removing the item cleans up everything.
    other = sign_up(client, "other@example.com")
    assert client.get(f"{API}/reading-list", headers=other).json()["items"] == []
    assert client.get(f"{item_url}/history", headers=other).status_code == 404
    assert client.delete(item_url, headers=headers).status_code == 204
    assert client.get(f"{API}/reading-list", headers=headers).json()["items"] == []
