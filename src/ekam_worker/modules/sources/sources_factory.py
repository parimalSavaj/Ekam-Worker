"""Builds the sources module, like the server's SourcesFactory: repositories and services → stage → use case
→ handler."""

from ekam_worker.infrastructure.external_services.extractors.text_file_extractor import TextFileExtractor
from ekam_worker.infrastructure.external_services.storage.storage_external_service import S3StorageService
from ekam_worker.infrastructure.repositories.source_pages.source_pages_repository import SourcePagesRepository
from ekam_worker.infrastructure.repositories.sources.sources_repository import SourcesRepository
from ekam_worker.modules.sources.application.extract_stage import ExtractStage
from ekam_worker.modules.sources.application.process_source_use_case import ProcessSourceUseCase
from ekam_worker.modules.sources.presentation.process_source_handler import ProcessSourceHandler
from ekam_worker.shared.config.settings import Settings
from ekam_worker.shared.services.database.pool import Pool


class SourcesFactory:
    @staticmethod
    def create(settings: Settings, pool: Pool) -> ProcessSourceHandler:
        extract = ExtractStage(S3StorageService(settings), TextFileExtractor(), SourcePagesRepository(pool))
        return ProcessSourceHandler(ProcessSourceUseCase(SourcesRepository(pool), extract))
