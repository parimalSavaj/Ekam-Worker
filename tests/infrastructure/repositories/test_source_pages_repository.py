"""Saving pages: in batches, replacing what an earlier run saved, and stopping when the source is deleted."""

from collections.abc import Iterator

from ekam_worker.infrastructure.repositories.source_pages.source_pages_repository import SourcePagesRepository
from setup.database import TestDb


def test_saves_the_pages_in_order_with_their_sizes(db: TestDb) -> None:
    source_id = db.add_source(type="text_file")

    count = SourcePagesRepository(db.pool, batch_size=2).replace_pages(source_id, ["one", "two", "three", "née"])

    assert count == 4
    assert db.pages(source_id) == [(1, "one", 3), (2, "two", 3), (3, "three", 5), (4, "née", 3)]


def test_running_twice_keeps_one_copy(db: TestDb) -> None:
    source_id = db.add_source(type="text_file")
    pages = SourcePagesRepository(db.pool, batch_size=2)

    pages.replace_pages(source_id, ["a", "b", "c"])
    pages.replace_pages(source_id, ["a", "b", "c"])

    assert db.pages(source_id) == [(1, "a", 1), (2, "b", 1), (3, "c", 1)]


def test_a_shorter_second_run_removes_the_extra_pages(db: TestDb) -> None:
    source_id = db.add_source(type="text_file")
    pages = SourcePagesRepository(db.pool, batch_size=2)

    pages.replace_pages(source_id, ["old 1", "old 2", "old 3", "old 4", "old 5"])
    count = pages.replace_pages(source_id, ["new 1", "new 2"])

    assert count == 2
    assert db.pages(source_id) == [(1, "new 1", 5), (2, "new 2", 5)]


def test_no_pages_removes_every_page(db: TestDb) -> None:
    source_id = db.add_source(type="text_file")
    pages = SourcePagesRepository(db.pool)
    pages.replace_pages(source_id, ["old"])

    assert pages.replace_pages(source_id, []) == 0
    assert db.pages(source_id) == []


def test_saves_each_batch_as_soon_as_it_is_full(db: TestDb) -> None:
    source_id = db.add_source(type="text_file")
    seen: list[int] = []

    def pages() -> Iterator[str]:
        for number in range(1, 6):
            seen.append(len(db.pages(source_id)))
            yield f"page {number}"

    SourcePagesRepository(db.pool, batch_size=2).replace_pages(source_id, pages())

    # Before pages 3 and 5 are read, the batch before them is already saved.
    assert seen == [0, 0, 2, 2, 4]


def test_stops_and_returns_none_when_the_source_is_deleted_meanwhile(db: TestDb) -> None:
    source_id = db.add_source(type="text_file")

    def pages() -> Iterator[str]:
        yield "page 1"
        yield "page 2"
        db.delete_source(source_id)
        yield "page 3"
        yield "page 4"

    assert SourcePagesRepository(db.pool, batch_size=2).replace_pages(source_id, pages()) is None
    assert db.pages(source_id) == []


def test_returns_none_for_a_source_that_does_not_exist(db: TestDb) -> None:
    missing = "00000000-0000-0000-0000-000000000000"

    assert SourcePagesRepository(db.pool).replace_pages(missing, ["text"]) is None
