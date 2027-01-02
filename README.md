# Ekam Worker

The background worker of [Ekam](https://github.com/parimalSavaj/Ekam): it turns stored sources (PDFs, web
pages, text files) into searchable knowledge. Written in Python. The design is in `PHASE-B-PLAN.md` of the
root repository.

The worker is built **one piece at a time**; each piece is tested before the next starts.

```
Node server ──saves the source, commits──> PostgreSQL
     └──────then sends {sourceId, stage: "extract"}──> AWS SQS ──> ekam-worker consume
                                                                     ├─ stored → processing
                                                                     ├─ text files: file from S3 → text → source_pages
                                                                     └─ ready, deletes the message
```

The code uses the same layers as the server: `domain/`, `infrastructure/`, `modules/`, `shared/` and `app.py`
(like `app.ts`). A message goes `queue_router` → handler → use case → repository, the way a request goes
route → controller → use case → repository. See `rules/general-rules.md`.

- **`ekam-worker consume`** receives `process-source` messages and moves the source `stored` → `processing`
  → `ready` (logs `Source processing`, then `Source ready`). Both changes are guarded: a repeated or late
  message logs `Message skipped: nothing left to do` and changes nothing. A message it cannot read, or whose
  source no longer exists, is logged and deleted. If the database is down, the message stays and comes back.
- **Extract (text files, piece W3):** between the two, the file is streamed from object storage, cleaned
  (encoding from the byte order mark or strict UTF-8, `\n` line endings, no NUL or control characters) and
  cut into pages of at most 100,000 characters (at a form feed, else a line break near the limit), saved in
  `source_pages` in batches of 20. Memory stays small whatever the file size, and running it again replaces
  the pages (`Source extracted` logs the counts). A file that is not UTF-8 or mostly NUL keeps its message
  (it ends in the dead-letter queue until W5 marks it `failed`); an empty file becomes `ready` without pages
  (`Source has no text`). PDFs and web pages have no extractor yet and become `ready` without pages.
- **`ekam-worker health`** exits 0 when the database, the queue and the storage bucket answer.

## Build order

| Piece | Adds | Status |
| --- | --- | --- |
| W1 | Receive the message sent after an upload and log the source | **Done** |
| W2 | Status changes: `stored` → `processing` → `ready`, guarded so a repeated message does nothing twice | **Done** |
| W3 | `source_pages` table and real extract for text files | **Done** |
| W4 | Extract for PDFs | Next |
| W5 | Permanent errors: a broken file becomes `failed` with a clear message | |
| W6 | Temporary errors: retry with a growing wait, `failed` after several tries | |
| W7 | Heartbeat for slow files | |
| W8 | Periodic check: resend lost messages | |
| W9+ | Chunk, embed and store, one piece each | |

A tested draft of W2 and W5–W8 (with fake stages) is on the `full-pipeline-draft` branch; later pieces copy
from it where it fits.

## Run it

With the rest of Ekam, from the root repository: `make start` starts the database, SQS (ElasticMQ) and the
worker, with live reload. `worker/.env` is optional there (copy `.env.example`).

On your machine, with the database and SQS from the root `docker compose` running:

```bash
uv sync
cp .env.example .env        # then fill in the DB_* and S3_* values from server/.env
uv run ekam-worker health
uv run ekam-worker consume
```

## Checks and tests

```bash
uv run ruff format .
uv run ruff check .
uv run pyright
uv run pytest
```

The tests start PostgreSQL, ElasticMQ and Silo (S3) with Testcontainers, so Docker must be running. They apply the
server's migrations from `../server/migrations` (set `EKAM_SERVER_MIGRATIONS` for another place). CI runs
the same checks on every push and pull request.

## Settings

Every setting is in `.env.example`, with what it does. The important ones:

| Setting | Meaning |
| --- | --- |
| `DB_*` or `DATABASE_URL` | The same database as the server |
| `SQS_QUEUE_URL`, `SQS_ENDPOINT_URL` | The queue. Leave the endpoint empty on AWS |
| `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | The uploaded files: the same values as `server/.env`. Leave the endpoint and keys empty on AWS |
| `WORKER_VISIBILITY_TIMEOUT_SECONDS` | How long a received message stays hidden while it is handled |
| `WORKER_WAIT_TIME_SECONDS` | How long one receive call waits for a message (long polling) |

## Rules

`AGENTS.md` and `rules/` hold the rules for changes in this repository.
