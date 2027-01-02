# Messaging rules (SQS, the queue router and handlers)

The design and the reasons are in `PHASE-B-PLAN.md` (root repository). The worker is built piece by piece
(`README.md`, "Build order"); these rules describe piece W3 and grow with each piece.

## The flow (piece W3)

1. The server saves a source, commits, and **then** sends a `process-source` message (stage `extract`) to SQS.
2. The queue router (`shared/services/queue/queue_router.py`) receives one message, reads its `type` and
   calls the handler registered in `app.py`: `ProcessSourceHandler` checks the body and calls
   `ProcessSourceUseCase`. When the handler returns, the router deletes the message.
3. The use case loads the source. If it no longer waits for the message's stage (`SourceEntity.waits_for`:
   `stored` waits for `extract`, `processing` waits for its own stage), it logs
   `Message skipped: nothing left to do` and changes nothing.
4. Otherwise it sets the source `processing` at the stage (`Source processing`) and runs the extract stage
   for text files (`rules/stages-rules.md`). Then it sets the source `ready` with no stage and
   `recovery_attempts = 0` (`Source ready`). Both updates are guarded by the state they expect. Chunk, embed
   and store do not exist yet (W9+); when they do, a stage moves the source to the next stage and sends its
   message instead of `ready`.

## Rules

- **Delivery is at least once.** A message can arrive twice or late. Every change checks the current state
  first (in the `WHERE` of its `UPDATE`) and does nothing when the work is already done. A source left
  `processing` at a stage by a crashed worker still waits for that stage, so the returning message finishes it.
- **Never delete a message before its work is done.** If reading the source fails (the database is down), the
  message stays and SQS delivers it again after `WORKER_VISIBILITY_TIMEOUT_SECONDS`.
- A message that can never be handled is logged and deleted: not JSON, an unknown `type`, or a body its
  handler refuses (the handler raises `InvalidMessageError`). A deleted source is logged and its message
  deleted too. Any other exception keeps the message.
- Message bodies hold ids only (`{"messageId", "type", "payload": {"sourceId", "stage"}}`), the same format the
  server sends (`QueueMessage` in the server). The worker loads fresh data. A new message type needs the same
  type on the server, and a module here with its validation, handler and use case, registered in `app.py`.

## Queues

- A **standard** SQS queue with a redrive policy to its dead-letter queue (set up in
  `elasticmq/elasticmq.conf` of the root repository). Not FIFO: FIFO only removes duplicates for 5 minutes,
  and later pieces must handle repeats anyway.
- In production the queues are created outside the application (infrastructure as code).

## Coming in later pieces

Retries with a growing delay (W6), the heartbeat for slow stages (W7), sending the next stage's message after
each commit, and the periodic check that resends lost messages (W8). A tested draft of all of them is on the
`full-pipeline-draft` branch.
