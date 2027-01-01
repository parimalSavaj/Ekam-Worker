"""Piece W2: moves a source stored → processing → ready when its process-source message arrives. There is no
real stage yet (W3 on), so the extract message takes the source straight to ready.

Delivery is at least once: a message can come twice or late. Both changes are guarded in the repository, so a
repeated message finds nothing left to do and changes nothing."""

import logging

from ekam_worker.infrastructure.repositories.sources.sources_repository_interface import ISourcesRepository
from ekam_worker.modules.sources.application.dtos.process_source_dto import ProcessSourceDto

logger = logging.getLogger(__name__)


class ProcessSourceUseCase:
    def __init__(self, sources: ISourcesRepository) -> None:
        self._sources = sources

    def execute(self, dto: ProcessSourceDto) -> None:
        context = {"sourceId": dto.source_id, "stage": dto.stage.value, "messageId": dto.message_id}
        source = self._sources.find_by_id(dto.source_id)
        if source is None:
            # Deleted since the upload: nothing to do, so the message is deleted too.
            logger.info("Source not found", extra=context)
            return
        if not source.waits_for(dto.stage):
            logger.info(
                "Message skipped: nothing left to do",
                extra={
                    **context,
                    "status": source.status.value,
                    "sourceStage": None if source.stage is None else source.stage.value,
                },
            )
            return
        if not self._sources.start_stage(dto.source_id, dto.stage):
            # Moved on (or deleted) between the read and the update, by another worker or the user.
            logger.info("Message skipped: nothing left to do", extra=context)
            return
        logger.info(
            "Source processing",
            extra={**context, "knowledgeBaseId": source.knowledge_base_id, "sourceType": source.type.value},
        )
        if not self._sources.mark_ready(dto.source_id, dto.stage):
            logger.info("Source had already moved on", extra=context)
            return
        logger.info("Source ready", extra=context)
