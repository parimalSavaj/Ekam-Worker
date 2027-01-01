"""Piece W1: shows that the message sent after an upload arrives. It finds the source and logs it, and
changes nothing. Later pieces add the status changes (W2) and the real stages (W3 on)."""

import logging

from ekam_worker.infrastructure.repositories.sources.sources_repository_interface import ISourcesRepository
from ekam_worker.modules.sources.application.dtos.process_source_dto import ProcessSourceDto

logger = logging.getLogger(__name__)


class ReceiveSourceUseCase:
    def __init__(self, sources: ISourcesRepository) -> None:
        self._sources = sources

    def execute(self, dto: ProcessSourceDto) -> None:
        context = {"sourceId": dto.source_id, "stage": dto.stage.value, "messageId": dto.message_id}
        source = self._sources.find_by_id(dto.source_id)
        if source is None:
            # Deleted since the upload: nothing to do, so the message is deleted too.
            logger.info("Source not found", extra=context)
            return
        logger.info(
            "Source received",
            extra={
                **context,
                "knowledgeBaseId": source.knowledge_base_id,
                "sourceType": source.type.value,
                "sourceName": source.name,
                "status": source.status.value,
            },
        )
