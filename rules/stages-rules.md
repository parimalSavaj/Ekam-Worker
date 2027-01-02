# Stage rules

The first real stage is extract (piece W3, text files; PDFs in W4). A stage lives in
`modules/sources/application/<name>_stage.py` and works through interfaces: storage, extractors and
repositories.

- A stage does its work and saves its output; it does not change the source's status or stage (its use case
  does that) and never sends messages.
- **Idempotent:** running a stage twice for the same source replaces its first output. Extract upserts pages
  on `(source_id, page_number)` in batches, then deletes pages numbered past the last one, so a repeat or a
  shorter rerun leaves exactly one copy.
- Save in small batches, each its own short transaction; never hold a transaction open while a file
  downloads. A run cut off halfway leaves part of its output, which the next run overwrites; later stages
  only read output once the source is past that stage.
- A stage only reads what earlier stages saved; it never redoes their work.
- Before saving, check the source still exists (it may be deleted while the stage runs) and save nothing if
  it is gone: each batch locks the source row with `FOR KEY SHARE` first, which also avoids a foreign key
  error.
- Input that can never work (an unreadable file) fails with a message for the user (W5). Anything else is
  retried (W6).
- No content of a source in logs: ids, sizes, counts and durations only.
- Big inputs are streamed or handled page by page, never read fully into memory.
- Every stage is behind an interface where a library or provider could change (extractor, chunker, embedding
  provider, `VectorStore`), so tests can use a fake and a provider can be swapped.
- Each stage comes with its own tests against real services.

## Extract for text files (W3)

`TextFileExtractor` holds the exact rules; in short:

- Encoding: the byte order mark decides (UTF-8, UTF-16 LE or BE, as the server accepts); without one, strict
  UTF-8. Bytes that are not valid raise `UnreadableTextError`; no other encoding is guessed.
- `\r\n` and `\r` become `\n`. NUL characters are removed; more than 1% NUL raises `UnreadableTextError`.
  Other control characters are removed (U+0000–U+001F except tab, newline and form feed; U+007F–U+009F).
- Pages of at most 100,000 characters: a form feed ends a page; a long page is cut at the last line break in
  its final 1,000 characters, else the last space there, else exactly at the limit. Blank pages are skipped.
- Text is otherwise kept as it is: Markdown and any HTML tags in a `.txt` stay in the text (a known limit).
- An empty file saves no pages; the source still becomes `ready` with the warning `Source has no text` (W5
  makes it `failed`). A size limit comes with W5: streaming already keeps memory small.
- The visibility timeout (60 seconds) is enough for text files: a 50 MB file takes a few seconds. The
  heartbeat (W7) must exist before slower stages (PDFs with many pages) rely on it.
