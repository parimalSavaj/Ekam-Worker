"""What kind of source it is. Keep in step with the server's SourceType and the CHECK on sources.type."""

from enum import StrEnum


class SourceType(StrEnum):
    PDF = "pdf"
    WEB_PAGE = "web_page"
    TEXT_FILE = "text_file"
