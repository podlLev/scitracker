from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from scitracker.domain.errors import DuplicateRecordError, InvalidValueError, RecordNotFoundError
from scitracker.domain.publication import Author, Publication
from scitracker.domain.topic import Topic
from scitracker.domain.user import User
from scitracker.storage.database import create_db_engine
from scitracker.storage.models import AuthorRow, ReadingItemRow
from scitracker.storage.repositories import (
    SqlPublicationRepository,
    SqlTopicRepository,
    SqlUserRepository,
)

NOW = datetime(2026, 11, 1, tzinfo=UTC)
FAKE_HASH = "not-a-real-hash"


def make_pub(doi: str | None = "10.1000/a", arxiv_id: str | None = None) -> Publication:
    return Publication(
        title="Title", authors=[Author("Ann Lee"), Author("Bob Ray")], doi=doi, arxiv_id=arxiv_id
    )


def test_publication_roundtrip_keeps_author_order(session: Session) -> None:
    repo = SqlPublicationRepository(session)
    saved = repo.add(make_pub())
    assert saved.id is not None
    loaded = repo.get(saved.id)
    assert loaded is not None
    assert [a.name for a in loaded.authors] == ["Ann Lee", "Bob Ray"]


def test_author_is_shared_between_publications(session: Session) -> None:
    repo = SqlPublicationRepository(session)
    repo.add(make_pub(doi="10.1000/a"))
    repo.add(make_pub(doi="10.1000/b"))
    names = session.scalars(select(func.count()).select_from(AuthorRow)).one()
    assert names == 2


def test_publication_without_doi_is_stored(session: Session) -> None:
    saved = SqlPublicationRepository(session).add(make_pub(doi=None, arxiv_id="2101.12345"))
    assert saved.doi is None
    assert saved.arxiv_id == "2101.12345"


def test_duplicate_doi_raises_and_session_stays_usable(session: Session) -> None:
    repo = SqlPublicationRepository(session)
    repo.add(make_pub())
    with pytest.raises(DuplicateRecordError):
        repo.add(make_pub())
    assert repo.count() == 1


def test_find_all_by_identifiers(session: Session) -> None:
    repo = SqlPublicationRepository(session)
    repo.add(make_pub(doi="10.1000/a", arxiv_id="2101.12345"))
    assert len(repo.find_all_by_identifiers(doi="10.1000/a", arxiv_id=None)) == 1
    assert len(repo.find_all_by_identifiers(doi=None, arxiv_id="2101.12345")) == 1
    assert repo.find_all_by_identifiers(doi="10.1000/zzz", arxiv_id=None) == []
    assert repo.find_all_by_identifiers(doi=None, arxiv_id=None) == []


def test_user_email_is_unique(session: Session) -> None:
    repo = SqlUserRepository(session)
    repo.add(User(email="a@example.com", password_hash=FAKE_HASH))
    with pytest.raises(DuplicateRecordError):
        repo.add(User(email="a@example.com", password_hash=FAKE_HASH))
    found = repo.get_by_email("a@example.com")
    assert found is not None
    assert found.id is not None
    assert repo.get_by_email("none@example.com") is None


def test_topics_are_listed_in_creation_order(session: Session) -> None:
    repo = SqlTopicRepository(session)
    repo.add(Topic(name="A", query="a"))
    repo.add(Topic(name="B", query="b"))
    assert [t.name for t in repo.list_all()] == ["A", "B"]


def _make_item_ids(session: Session) -> tuple[int, int]:
    user = SqlUserRepository(session).add(User(email="u@example.com", password_hash=FAKE_HASH))
    pub = SqlPublicationRepository(session).add(make_pub())
    assert user.id is not None
    assert pub.id is not None
    return user.id, pub.id


def test_reading_list_has_no_duplicates_per_user(session: Session) -> None:
    user_id, pub_id = _make_item_ids(session)
    session.add(ReadingItemRow(user_id=user_id, publication_id=pub_id, added_at=NOW))
    session.add(ReadingItemRow(user_id=user_id, publication_id=pub_id, added_at=NOW))
    with pytest.raises(IntegrityError):
        session.flush()


def test_done_status_requires_finish_date(session: Session) -> None:
    user_id, pub_id = _make_item_ids(session)
    session.add(ReadingItemRow(user_id=user_id, publication_id=pub_id, added_at=NOW, status="done"))
    with pytest.raises(IntegrityError):
        session.flush()


def test_duplicate_author_in_one_publication_is_stored_once(session: Session) -> None:
    pub = Publication(title="T", authors=[Author("Ann Lee"), Author("Ann Lee")], doi="10.1000/dup")
    saved = SqlPublicationRepository(session).add(pub)
    assert [a.name for a in saved.authors] == ["Ann Lee"]


def test_update_fills_gaps_and_replaces_authors(session: Session) -> None:
    repo = SqlPublicationRepository(session)
    saved = repo.add(Publication(title="T", authors=[Author("Ann Lee")], doi="10.1000/a"))
    saved.arxiv_id = "2101.00001"
    saved.authors = [Author("Ann Lee"), Author("Bob Ray")]
    repo.update(saved)
    assert saved.id is not None
    loaded = repo.get(saved.id)
    assert loaded is not None
    assert loaded.arxiv_id == "2101.00001"
    assert [a.name for a in loaded.authors] == ["Ann Lee", "Bob Ray"]


def test_update_of_unknown_publication_raises(session: Session) -> None:
    with pytest.raises(RecordNotFoundError):
        SqlPublicationRepository(session).update(
            make_pub().__class__(title="T", authors=[], doi="10.1000/a", id=999_999)
        )


def test_update_without_id_is_rejected(session: Session) -> None:
    with pytest.raises(InvalidValueError):
        SqlPublicationRepository(session).update(make_pub())


def test_update_with_clashing_doi_raises_and_session_stays_usable(session: Session) -> None:
    repo = SqlPublicationRepository(session)
    repo.add(make_pub(doi="10.1000/a"))
    other = repo.add(make_pub(doi="10.1000/b"))
    other.doi = "10.1000/a"
    with pytest.raises(DuplicateRecordError):
        repo.update(other)
    assert repo.count() == 2


def test_link_topic_is_idempotent(session: Session) -> None:
    pub = SqlPublicationRepository(session).add(make_pub())
    topic = SqlTopicRepository(session).add(Topic(name="A", query="a"))
    assert pub.id is not None
    assert topic.id is not None
    repo = SqlPublicationRepository(session)
    assert repo.link_topic(pub.id, topic.id) is True
    assert repo.link_topic(pub.id, topic.id) is False


def test_failed_insert_leaves_no_orphan_authors(session: Session) -> None:
    repo = SqlPublicationRepository(session)
    repo.add(make_pub(doi="10.1000/a"))
    with pytest.raises(DuplicateRecordError):
        repo.add(Publication(title="T", authors=[Author("Zed Nobody")], doi="10.1000/a"))
    assert session.scalars(select(AuthorRow).where(AuthorRow.name == "Zed Nobody")).first() is None


def test_topic_visibility_queries_and_delete(session: Session) -> None:
    owner = SqlUserRepository(session).add(User(email="o@example.com", password_hash="h"))
    assert owner.id is not None
    repo = SqlTopicRepository(session)
    public = repo.add(Topic(name="Public", query="p"))
    private = repo.add(Topic(name="Private", query="q", owner_id=owner.id))
    assert [t.name for t in repo.list_public()] == ["Public"]
    assert [t.name for t in repo.list_owned(owner.id)] == ["Private"]
    assert public.id is not None
    assert private.id is not None
    found = repo.get(private.id)
    assert found is not None
    assert found.owner_id == owner.id
    assert repo.delete(private.id) is True
    assert repo.delete(private.id) is False
    assert repo.get(private.id) is None


def test_user_lookup_by_id(session: Session) -> None:
    repo = SqlUserRepository(session)
    saved = repo.add(User(email="a@example.com", password_hash="h"))
    assert saved.id is not None
    found = repo.get(saved.id)
    assert found is not None
    assert found.email == "a@example.com"
    assert repo.get(999_999) is None


def count_statements(session: Session, work: Callable[[], object]) -> int:
    statements = 0

    def on_execute(*_: object) -> None:
        nonlocal statements
        statements += 1

    engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", on_execute)
    try:
        work()
    finally:
        event.remove(engine, "before_cursor_execute", on_execute)
    return statements


def test_authors_keep_publication_order_and_are_shared(session: Session) -> None:
    repo = SqlPublicationRepository(session)
    saved = repo.add(
        Publication(
            title="T",
            authors=[Author("Zed"), Author("Ann"), Author("Zed"), Author("Bob")],
            doi="10.1000/order",
        )
    )
    assert [a.name for a in saved.authors] == ["Zed", "Ann", "Bob"]
    repo.add(Publication(title="U", authors=[Author("Ann")], doi="10.1000/order2"))
    assert session.scalar(select(func.count()).select_from(AuthorRow)) == 3


def test_authors_cost_the_same_number_of_statements_however_many_there_are(
    session: Session,
) -> None:
    repo = SqlPublicationRepository(session)
    few = Publication(title="A", authors=[Author(f"Few {n}") for n in range(3)], doi="10.1000/few")
    many = Publication(
        title="B", authors=[Author(f"Many {n}") for n in range(12)], doi="10.1000/many"
    )
    assert (
        count_statements(session, lambda: repo.add(many))
        <= count_statements(session, lambda: repo.add(few)) + 1
    )


def test_engine_hides_bound_parameters_in_errors() -> None:
    assert create_db_engine("postgresql+psycopg://u:p@127.0.0.1:1/x").hide_parameters is True


def test_topic_update_stores_the_new_fields_and_rejects_a_missing_topic(session: Session) -> None:
    repo = SqlTopicRepository(session)
    topic = repo.add(Topic(name="A", query="a"))
    updated = repo.update(Topic(name="B", query="b", owner_id=None, id=topic.id))
    assert (updated.name, updated.query) == ("B", "b")
    assert [(t.name, t.query) for t in repo.list_all()] == [("B", "b")]
    with pytest.raises(RecordNotFoundError):
        repo.update(Topic(name="X", query="x", id=999_999))
