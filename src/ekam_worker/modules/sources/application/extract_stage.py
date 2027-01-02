"""The extract stage: reads a source's file from storage and saves its text in source_pages.

Piece W3 extracts text files; PDFs come in W4 and web pages later. Following rules/stages-rules.md it only
saves its output: the use case changes the source's status. The file streams from storage through the
extractor into the database page batch by page batch, so memory stays small whatever the file size."""

import time
from dataclasses import dataclass

from ekam_worker.domain.entities.source import SourceEntity
from ekam_worker.domain.enums.source_type import SourceType
from ekam_worker.infrastructure.external_services.extractors.extractor_types import ExtractionStats
from ekam_worker.infrastructure.external_services.extractors.text_file_extractor_interface import (
    ITextFileExtractor,
)
from ekam_worker.infrastructure.external_services.storage.storage_external_service_interface import IStorageService
from ekam_worker.infrastructure.repositories.source_pages.source_pages_repository_interface import (
    ISourcePagesRepository,
)


@dataclass(frozen=True)
class ExtractResult:
    # None when the source was deleted while it was extracted: nothing more was saved.
    page_count: int | None
    stats: ExtractionStats
    duration_ms: int


class ExtractStage:
    def __init__(
        self, storage: IStorageService, text_file_extractor: ITextFileExtractor, pages: ISourcePagesRepository
    ) -> None:
        self._storage = storage
        self._text_file_extractor = text_file_extractor
        self._pages = pages

    @staticmethod
    def supports(source: SourceEntity) -> bool:
        return source.type is SourceType.TEXT_FILE

    def run(self, source: SourceEntity) -> ExtractResult:
        if source.storage_key is None:
            # The CHECK on sources gives every file a key; this would be a broken row.
            raise ValueError(f"Source {source.id} has no storage key")
        started = time.monotonic()
        stats = ExtractionStats()
        text_pages = self._text_file_extractor.pages(self._storage.stream(source.storage_key), stats)
        page_count = self._pages.replace_pages(source.id, text_pages)
        return ExtractResult(page_count, stats, int((time.monotonic() - started) * 1000))
