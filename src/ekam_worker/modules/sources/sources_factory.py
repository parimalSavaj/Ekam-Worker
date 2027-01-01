"""Builds the sources module, like the server's SourcesFactory: repository → use case → handler."""

from ekam_worker.infrastructure.repositories.sources.sources_repository import SourcesRepository
from ekam_worker.modules.sources.application.receive_source_use_case import ReceiveSourceUseCase
from ekam_worker.modules.sources.presentation.process_source_handler import ProcessSourceHandler
from ekam_worker.shared.services.database.pool import Pool


class SourcesFactory:
    @staticmethod
    def create(pool: Pool) -> ProcessSourceHandler:
        return ProcessSourceHandler(ReceiveSourceUseCase(SourcesRepository(pool)))
