# Worker implementation instructions

These are deliberate project instructions for every change inside this worker repository. The files in
`rules/` are the source of truth. Read `rules/general-rules.md` before the first change in a task, then the
documents for the files being changed:

| Work | Rule documents |
| --- | --- |
| Anything that receives messages | `messaging-rules.md` |
| Pipeline stages (from piece W3) | `stages-rules.md` |
| SQL, the connection pool, reading or writing rows | `database-rules.md` |
| Tests | `testing-rules.md` |

All paths are relative to `rules/`.

## What this repository is

- The Python background worker of Ekam (Phase B in `PHASE-B-PLAN.md` of the root repository). It will turn
  stored sources into searchable knowledge in four stages: extract, chunk, embed, store.
- It is built **one piece at a time** (`README.md`, "Build order"). Build only the current piece, test it,
  and stop; never add parts of later pieces early.
- Now (piece W3): one process, `ekam-worker consume`, receives `process-source` messages from AWS SQS and
  moves the source `stored` → `processing` → `ready`, guarded so a repeated or late message changes nothing.
  For text files it runs the first real stage, extract: the file's text is saved in `source_pages`. PDFs
  (W4) and web pages have no extractor yet and go to `ready` without pages.
- It has no HTTP API. It talks to PostgreSQL, SQS and object storage, and later model providers.
- The layers match the server (`domain/`, `infrastructure/`, `modules/`, `shared/`, plus `app.py` like
  `app.ts`); see the layout in `rules/general-rules.md`.

## Repository independence

- Own every dependency, setting and script here. Never import code from the server or the client.
- **The schema belongs to the server** (`server/migrations`). Never create or change tables here. A new
  column is a server migration first, then a worker change.
- The one deliberate exception: the tests apply the server's migration files (`EKAM_SERVER_MIGRATIONS`,
  by default `../server/migrations`; CI checks out the server repository). That is how a renamed column is
  caught before it breaks production. It reads SQL files only, never code.
- Keep `.env.example` up to date with every setting. Real `.env` files are never committed.

## Every change

- Run `uv run ruff format .`, `uv run ruff check .`, `uv run pyright` and `uv run pytest` before finishing.
  CI runs the same checks on every push and pull request.
- Add or change tests with the code. A new failure path needs a test that makes it happen.
- Update `README.md` when a command, a setting or the way to run the worker changes, and mark the piece done
  in its build order.
