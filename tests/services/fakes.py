from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime

from scitracker.domain.errors import DuplicateRecordError
from scitracker.domain.publication import Publication
from scitracker.domain.reading import Note, ReadingItem, StatusChange
from scitracker.domain.status import ReadingStatus
from scitracker.domain.topic import Topic
from scitracker.domain.user import User
from scitracker.services.errors import SourceError
from scitracker.services.ports import (
    AuthorCount,
    MonthlyCount,
    ReadingCounts,
    SearchCriteria,
    SourceResult,
)


class InMemoryPublicationRepository:
    """Test double that honours the same uniqueness rules as the database."""

    def __init__(self) -> None:
        self._items: dict[int, Publication] = {}
        self._links: set[tuple[int, int]] = set()
        self._next_id = 1

    def _clashes(self, publication: Publication) -> bool:
        return any(
            (publication.doi is not None and other.doi == publication.doi)
            or (publication.arxiv_id is not None and other.arxiv_id == publication.arxiv_id)
            for other in self._items.values()
            if other.id != publication.id
        )

    def add(self, publication: Publication) -> Publication:
        if self._clashes(publication):
            raise DuplicateRecordError("duplicate identifier")
        new_id = self._next_id
        self._next_id += 1
        self._items[new_id] = replace(publication, id=new_id)
        return self._items[new_id]

    def update(self, publication: Publication) -> Publication:
        assert publication.id is not None
        if self._clashes(publication):
            raise DuplicateRecordError("duplicate identifier")
        self._items[publication.id] = replace(publication)
        return self._items[publication.id]

    def get(self, publication_id: int) -> Publication | None:
        return self._items.get(publication_id)

    def find_all_by_identifiers(
        self, *, doi: str | None, arxiv_id: str | None
    ) -> list[Publication]:
        return [
            replace(item)
            for item in self._items.values()
            if (doi is not None and item.doi == doi)
            or (arxiv_id is not None and item.arxiv_id == arxiv_id)
        ]

    def link_topic(self, publication_id: int, topic_id: int) -> bool:
        key = (publication_id, topic_id)
        if key in self._links:
            return False
        self._links.add(key)
        return True

    def count(self) -> int:
        return len(self._items)


class StubSource:
    def __init__(
        self,
        name: str,
        publications: list[Publication] | None = None,
        *,
        rejected: int = 0,
        error: Exception | None = None,
    ) -> None:
        self.name = name
        self._result = SourceResult(publications or [], rejected)
        self._error = error

    async def search(self, query: str, *, limit: int = 50) -> SourceResult:
        if self._error is not None:
            raise self._error
        return self._result


def unavailable(name: str) -> StubSource:
    return StubSource(name, error=SourceError(name, "giving up after 3 attempts: HTTP 503"))


class InMemoryUserRepository:
    def __init__(self) -> None:
        self._items: dict[int, User] = {}

    def add(self, user: User) -> User:
        if self.get_by_email(user.email) is not None:
            raise DuplicateRecordError("email taken")
        stored = replace(user, id=len(self._items) + 1)
        self._items[stored.id or 0] = stored
        return stored

    def get(self, user_id: int) -> User | None:
        return self._items.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        return next((u for u in self._items.values() if u.email == email), None)


class InMemoryTopicRepository:
    def __init__(self) -> None:
        self._items: dict[int, Topic] = {}

    def add(self, topic: Topic) -> Topic:
        stored = replace(topic, id=len(self._items) + 1)
        self._items[stored.id or 0] = stored
        return stored

    def get(self, topic_id: int) -> Topic | None:
        return self._items.get(topic_id)

    def list_all(self) -> list[Topic]:
        return list(self._items.values())

    def list_public(self) -> list[Topic]:
        return [t for t in self._items.values() if t.owner_id is None]

    def list_owned(self, owner_id: int) -> list[Topic]:
        return [t for t in self._items.values() if t.owner_id == owner_id]

    def update(self, topic: Topic) -> Topic:
        assert topic.id is not None
        self._items[topic.id] = replace(topic)
        return replace(topic)

    def delete(self, topic_id: int) -> bool:
        return self._items.pop(topic_id, None) is not None


class FakeHasher:
    def __init__(self) -> None:
        self.hashed = 0
        self.verified_with: list[str | None] = []

    def hash_password(self, password: str) -> str:
        self.hashed += 1
        return f"hashed:{password}"

    def verify_password(self, password_hash: str | None, password: str) -> bool:
        self.verified_with.append(password_hash)
        return password_hash == f"hashed:{password}"


class StubPublicationReader:
    def __init__(self, *known_ids: int) -> None:
        self._known = set(known_ids)

    def get(self, publication_id: int) -> Publication | None:
        if publication_id not in self._known:
            return None
        return Publication(
            title="Known", authors=[], doi=f"10.1000/{publication_id}", id=publication_id
        )

    def search(
        self, criteria: SearchCriteria, *, after_id: int | None, limit: int
    ) -> list[Publication]:
        return []


class InMemoryReadingListRepository:
    def __init__(self, publications: dict[int, Publication] | None = None) -> None:
        self.publications = publications or {}
        self.items: dict[int, ReadingItem] = {}
        self.changes: dict[int, list[StatusChange]] = {}
        self.notes: dict[int, list[Note]] = {}
        self.locked: list[int] = []

    def list_with_publications(
        self, user_id: int, *, status: ReadingStatus | None
    ) -> list[tuple[ReadingItem, Publication]]:
        rows = sorted(self.items.values(), key=lambda item: item.id or 0)
        return [
            (replace(item), self.publications[item.publication_id])
            for item in rows
            if item.user_id == user_id
            and (status is None or item.status is status)
            and item.publication_id in self.publications
        ]

    def add_if_absent(
        self, user_id: int, publication_id: int, at: datetime
    ) -> tuple[ReadingItem, bool]:
        for item in self.items.values():
            if (item.user_id, item.publication_id) == (user_id, publication_id):
                return replace(item), False
        new = ReadingItem(
            user_id=user_id, publication_id=publication_id, added_at=at, id=len(self.items) + 1
        )
        self.items[new.id or 0] = new
        return replace(new), True

    def get(self, item_id: int, user_id: int) -> ReadingItem | None:
        item = self.items.get(item_id)
        return replace(item) if item is not None and item.user_id == user_id else None

    def get_for_update(self, item_id: int, user_id: int) -> ReadingItem | None:
        self.locked.append(item_id)
        return self.get(item_id, user_id)

    def save_status(self, item: ReadingItem, change: StatusChange) -> None:
        assert item.id is not None
        self.items[item.id] = replace(item)
        self.changes.setdefault(item.id, []).append(change)

    def list_for_user(
        self, user_id: int, *, status: ReadingStatus | None, after_id: int | None, limit: int
    ) -> list[ReadingItem]:
        found = [
            replace(i)
            for i in sorted(self.items.values(), key=lambda i: -(i.id or 0))
            if i.user_id == user_id
            and (status is None or i.status is status)
            and (after_id is None or (i.id or 0) < after_id)
        ]
        return found[:limit]

    def delete(self, item_id: int, user_id: int) -> bool:
        if self.get(item_id, user_id) is None:
            return False
        del self.items[item_id]
        self.changes.pop(item_id, None)
        self.notes.pop(item_id, None)
        return True

    def history(self, item_id: int) -> list[StatusChange]:
        return list(self.changes.get(item_id, []))

    def add_note(self, note: Note) -> Note:
        assert note.reading_item_id is not None
        stored = replace(note, id=sum(len(v) for v in self.notes.values()) + 1)
        self.notes.setdefault(note.reading_item_id, []).append(stored)
        return stored

    def list_notes(self, item_id: int) -> list[Note]:
        return list(self.notes.get(item_id, []))

    def update_note(self, item_id: int, note_id: int, text: str) -> Note | None:
        notes = self.notes.get(item_id, [])
        for index, note in enumerate(notes):
            if note.id == note_id:
                notes[index] = replace(note, text=text)
                return notes[index]
        return None

    def delete_note(self, item_id: int, note_id: int) -> bool:
        notes = self.notes.get(item_id, [])
        kept = [note for note in notes if note.id != note_id]
        self.notes[item_id] = kept
        return len(kept) != len(notes)


class StubStatsRepository:
    def __init__(
        self,
        monthly: list[MonthlyCount] | None = None,
        authors: list[AuthorCount] | None = None,
        reading: ReadingCounts | None = None,
    ) -> None:
        self.monthly = monthly or []
        self.authors = authors or []
        self.reading = reading or ReadingCounts(0, 0, dict.fromkeys(ReadingStatus, 0))
        self.last_monthly: tuple[list[int], date, date] | None = None
        self.last_authors: tuple[int, date | None, date | None, int] | None = None
        self.last_reading: tuple[int, datetime, datetime] | None = None

    def monthly_counts(
        self, topic_ids: Sequence[int], *, start: date, end: date
    ) -> list[MonthlyCount]:
        self.last_monthly = (list(topic_ids), start, end)
        return self.monthly

    def top_authors(
        self, topic_id: int, *, start: date | None, end: date | None, limit: int
    ) -> list[AuthorCount]:
        self.last_authors = (topic_id, start, end, limit)
        return self.authors[:limit]

    def reading_counts(self, user_id: int, *, start: datetime, end: datetime) -> ReadingCounts:
        self.last_reading = (user_id, start, end)
        return self.reading
