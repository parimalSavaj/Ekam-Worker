# Stage rules

There are no stages yet: the first real one (extract) arrives in piece W3. These rules apply from then on.

- A stage does its work and saves its output; it does not change the source's status or stage (its use case
  does that) and never sends messages.
- **Idempotent:** running a stage twice for the same source replaces its first output. For example, extract
  deletes the source's pages before inserting new ones, in one transaction.
- A stage only reads what earlier stages saved; it never redoes their work.
- Before saving, check the source still exists (it may be deleted while the stage runs) and save nothing if
  it is gone.
- Input that can never work (an unreadable file) fails with a message for the user (W5). Anything else is
  retried (W6).
- No content of a source in logs: ids, sizes, counts and durations only.
- Big inputs are streamed or handled page by page, never read fully into memory.
- Every stage is behind an interface where a library or provider could change (extractor, chunker, embedding
  provider, `VectorStore`), so tests can use a fake and a provider can be swapped.
- Each stage comes with its own tests against real services.
