# General rules

## Language and tools

- Python 3.14, managed with uv. Add dependencies with `uv add` (or `uv add --dev`), commit `uv.lock`.
- ruff formats and lints, pyright checks types in strict mode. No `# type: ignore` without a reason in the
  same line; prefer `# pyright: ignore[rule]` naming the rule.
- Settings only come from `ekam_worker.config.Settings` (pydantic-settings). No other module reads the
  environment. Every setting has a default that works locally or a clear error.
- Secrets are `SecretStr`, never logged and never part of an error message.

## Layout

The same layers as the server (`server/src`). `src/ekam_worker/` is the worker's `src/`: Python needs the
package name for imports and for the `ekam-worker` command. File names use `_` instead of the server's
`-` and `.` (`sources.repository.ts` → `sources_repository.py`).

```
src/ekam_worker/
├── __main__.py                  # like server.ts: the command line (consume, health)
├── app.py                       # like app.ts: pool, queue, and one handler per message type; health
├── domain/
│   ├── entities/source.py       # SourceEntity
│   └── enums/                   # SourceStatus, SourceStage, SourceType
├── infrastructure/
│   ├── external_services/
│   │   ├── storage/             # IStorageService, S3StorageService (streams files in 1 MB pieces)
│   │   └── extractors/          # ITextFileExtractor, TextFileExtractor, ExtractionStats, UnreadableTextError
│   └── repositories/
│       ├── sources/             # ISourcesRepository and its SQL (guarded status changes)
│       └── source_pages/        # ISourcePagesRepository: pages saved in batches
├── modules/
│   └── sources/
│       ├── sources_factory.py   # repositories and services → stage → use case → handler
│       ├── presentation/        # process_source_handler.py (like a controller), process_source_validation.py
│       └── application/         # process_source_use_case.py, extract_stage.py, dtos/
└── shared/
    ├── config/settings.py       # Settings
    ├── core/errors.py           # InvalidMessageError
    └── services/
        ├── database/pool.py     # the connection pool
        ├── logger/logger.py     # JSON or text logs
        └── queue/               # IQueueService, SqsQueueService, types, queue_router.py
```

How one message flows, compared with an HTTP request on the server:

```
Server:  HTTP request → route        → controller → use case → repository → PostgreSQL
Worker:  SQS message  → queue_router → handler    → use case → repository → PostgreSQL
```

- `queue_router.py` receives messages, reads `type`, calls the handler registered for it in `app.py`, and
  deletes the message when the handler returns.
- A handler only checks the body, builds a DTO and calls a use case. The work is in the use case. SQL is
  only in repositories. A use case depends on the repository interface, never on SQL.
- A new message type is a new module with its own handler, registered in `app.handlers()`.
- A stage (`application/*_stage.py`) does the work of one pipeline stage through interfaces (storage,
  extractors, repositories); the use case runs it and changes the status. Later pieces add extractors (PDF in
  W4) and stages; they never put work in a handler or SQL in a use case.

## Style

- Small functions with type hints everywhere. Dataclasses (frozen) or pydantic models for data, never bare
  dicts across module boundaries.
- Comments say why, not what.
- Log with `logging.getLogger(__name__)` and context in `extra={...}` (camelCase keys, like the server):
  `logger.info("Source processing", extra={"sourceId": ..., "stage": ...})`. Never log content of sources.

## Errors

- A message that cannot be read, whose source is gone, or whose source no longer waits for its stage, is
  logged and deleted. Any other error (the database down) leaves the message, so SQS delivers it again after
  its visibility timeout.
- Retries with a growing delay and `PermanentStageError` for input that can never work come with pieces W5
  and W6 (see `README.md`, "Build order").
