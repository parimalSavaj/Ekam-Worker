"""Moves a source stored → processing → ready when its process-source message arrives, running the extract
stage for the types that have an extractor (text files since piece W3). Chunk, embed and store come in W9+,
so after extract the source goes straight to ready; types without an extractor yet (PDFs until W4, web
pages later) go to ready without pages, as in W2.

Delivery is at least once: a message can come twice or late. The status changes are guarded in the
repository and extract replaces its own output, so a repeated message changes nothing or redoes the same
work."""

import logging

from ekam_worker.infrastructure.repositories.sources.sources_repository_interface import ISourcesRepository
from ekam_worker.modules.sources.application.dtos.process_source_dto import ProcessSourceDto
from ekam_worker.modules.sources.application.extract_stage import ExtractStage

logger = logging.getLogger(__name__)


class ProcessSourceUseCase:
    def __init__(self, sources: ISourcesRepository, extract: ExtractStage) -> None:
        self._sources = sources
        self._extract = extract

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

        if ExtractStage.supports(source):
            result = self._extract.run(source)
            if result.page_count is None:
                logger.info("Source deleted while it was extracted", extra=context)
                return
            extracted = {
                **context,
                "pageCount": result.page_count,
                "characterCount": result.stats.characters_saved,
                "nulCharactersRemoved": result.stats.nul_characters_removed,
                "controlCharactersRemoved": result.stats.control_characters_removed,
                "blankPagesSkipped": result.stats.blank_pages_skipped,
                "durationMs": result.duration_ms,
            }
            logger.info("Source extracted", extra=extracted)
            if result.page_count == 0:
                # W5 marks such a source failed ("The file has no text."); until then it becomes ready.
                logger.warning("Source has no text", extra=context)
        else:
            logger.info("No extractor for this type yet", extra={**context, "sourceType": source.type.value})

        if not self._sources.mark_ready(dto.source_id, dto.stage):
            logger.info("Source had already moved on", extra=context)
            return
        logger.info("Source ready", extra=context)
