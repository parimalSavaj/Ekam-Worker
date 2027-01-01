"""The guarded updates on sources: each changes a row only from the state it expects, so the second of two
identical calls (a repeated message, or two workers at once) changes nothing and says so."""

from ekam_worker.domain.enums.source_stage import SourceStage
from ekam_worker.domain.enums.source_status import SourceStatus
from ekam_worker.infrastructure.repositories.sources.sources_repository import SourcesRepository
from setup.database import TestDb


def test_find_by_id_reads_the_stage(db: TestDb) -> None:
    source_id = db.add_source(status="processing", stage="embed")

    source = SourcesRepository(db.pool).find_by_id(source_id)

    assert source is not None
    assert (source.status, source.stage) == (SourceStatus.PROCESSING, SourceStage.EMBED)


def test_start_stage_moves_a_stored_source_to_processing_at_extract(db: TestDb) -> None:
    source_id = db.add_source()

    assert SourcesRepository(db.pool).start_stage(source_id, SourceStage.EXTRACT) is True

    row = db.source(source_id)
    assert row is not None
    assert (row.status, row.stage) == ("processing", "extract")


def test_start_stage_again_at_the_same_stage_is_allowed(db: TestDb) -> None:
    # The message came back after a crash: the stage starts again.
    source_id = db.add_source(status="processing", stage="extract")

    assert SourcesRepository(db.pool).start_stage(source_id, SourceStage.EXTRACT) is True


def test_start_stage_refuses_any_other_state(db: TestDb) -> None:
    sources = SourcesRepository(db.pool)
    stored = db.add_source()
    ready = db.add_source(status="ready")
    failed = db.add_source(status="failed", stage="extract", error_message="Broken file.")
    at_chunk = db.add_source(status="processing", stage="chunk")

    assert sources.start_stage(stored, SourceStage.CHUNK) is False
    assert sources.start_stage(ready, SourceStage.EXTRACT) is False
    assert sources.start_stage(failed, SourceStage.EXTRACT) is False
    assert sources.start_stage(at_chunk, SourceStage.EXTRACT) is False
    assert sources.start_stage("00000000-0000-0000-0000-000000000000", SourceStage.EXTRACT) is False


def test_mark_ready_changes_the_source_once(db: TestDb) -> None:
    sources = SourcesRepository(db.pool)
    source_id = db.add_source(status="processing", stage="extract", recovery_attempts=1)

    assert sources.mark_ready(source_id, SourceStage.EXTRACT) is True
    assert sources.mark_ready(source_id, SourceStage.EXTRACT) is False

    row = db.source(source_id)
    assert row is not None
    assert (row.status, row.stage, row.recovery_attempts) == ("ready", None, 0)


def test_mark_ready_refuses_a_source_that_is_not_processing_at_this_stage(db: TestDb) -> None:
    sources = SourcesRepository(db.pool)
    stored = db.add_source()
    at_chunk = db.add_source(status="processing", stage="chunk")

    assert sources.mark_ready(stored, SourceStage.EXTRACT) is False
    assert sources.mark_ready(at_chunk, SourceStage.EXTRACT) is False
