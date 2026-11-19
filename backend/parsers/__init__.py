"""Parsers package: BaseParser and specialized source implementations."""
from backend.parsers.base import (
    APIParser,
    BaseParser,
    HTMLParser,
    RSSParser,
    TelegramParser,
    get_parser_for_source,
)

__all__ = [
    "BaseParser",
    "RSSParser",
    "HTMLParser",
    "APIParser",
    "TelegramParser",
    "get_parser_for_source",
]
