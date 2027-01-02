# Testing rules

- pytest, with real services started by Testcontainers: PostgreSQL 17 with the **server's migrations**,
  ElasticMQ (an SQS-compatible server) and Silo (S3-compatible, the image of local development). No mocks of
  the database, the queue or storage. Docker must be running.
- Layout, like the server: `tests/setup/` holds the helpers (`database.py` starts PostgreSQL and has `TestDb`,
  `queue.py` starts ElasticMQ and has `TestQueue`, `storage.py` starts Silo and has `TestStorage`,
  `messages.py` has message bodies). `tests/conftest.py` turns
  them into fixtures. Tests mirror the source: `tests/shared/` and `tests/modules/<module>/`.
- The containers start once per run, with one bucket. Each test gets its own queue (`queue`) and its own
  user and knowledge base (`db`), removed again after the test; file keys contain the source id. `router` is the queue router with the handlers `app.py`
  registers, as in production.
- Test through the real flow: put the file in storage, send a message to the queue, let the router handle
  it, then read the database and the queue. Pure code (the extractor) is tested directly, without containers.
- Big inputs get a test that streams a generated file and checks peak memory with `tracemalloc`.
- Helper files in `tests/setup/` are never named `test_*.py`, so pytest does not collect them. Each test
  file name is unique across folders.
- Every rule in `messaging-rules.md` has a test. A new piece adds tests for its own rules and failure paths.
- Tests that start threads or wait for timeouts keep the times small (visibility 2 seconds) and are run a few
  times before committing, to catch flaky timing.
- Run: `uv run pytest`. Set `EKAM_SERVER_MIGRATIONS` when the server is not at `../server`.
