"""What extractors report besides the pages, and the error for text that cannot be read."""

from dataclasses import dataclass


@dataclass
class ExtractionStats:
    """Filled in while the pages are read, so the stage can log sizes (never content) at the end."""

    # Decoded characters before cleaning; the NUL share is measured against this.
    characters_read: int = 0
    # Characters in the pages that were kept: the sum of their char_count in source_pages.
    characters_saved: int = 0
    nul_characters_removed: int = 0
    control_characters_removed: int = 0
    blank_pages_skipped: int = 0


class UnreadableTextError(Exception):
    """The file cannot be read as text (not UTF-8, or mostly NUL characters). Retrying cannot fix it.
    The message is safe to show the user. Piece W3 lets it keep the message (it ends in the dead-letter
    queue); W5 marks the source failed with this message instead."""

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message
