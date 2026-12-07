"""Token counting utilities using tiktoken with an offline lossless fallback."""

from functools import lru_cache
import re
from typing import Protocol

import requests
import tiktoken

from app.core.logging import get_logger

logger = get_logger(__name__)
_WORD_PIECE_RE = re.compile(r"\S+\s*|\s+")


class TokenEncoder(Protocol):
    """Minimal encoder interface compatible with tiktoken.Encoding."""

    def encode(self, text: str) -> list[int]:
        """Encode string into token IDs."""

    def decode(self, tokens: list[int]) -> str:
        """Decode token IDs back into string."""


class _OfflineWordPieceEncoder:
    """Lossless offline fallback tokenizer used when tiktoken BPE cache is unreachable."""

    def __init__(self) -> None:
        self._str_to_id: dict[str, int] = {}
        self._id_to_str: list[str] = []

    def encode(self, text: str) -> list[int]:
        """Split text into word/whitespace pieces and map to integer IDs."""
        ids: list[int] = []
        for piece in _WORD_PIECE_RE.findall(text):
            token_id = self._str_to_id.get(piece)
            if token_id is None:
                token_id = len(self._id_to_str)
                self._str_to_id[piece] = token_id
                self._id_to_str.append(piece)
            ids.append(token_id)
        return ids

    def decode(self, tokens: list[int]) -> str:
        """Reconstruct string from token IDs."""
        return "".join(self._id_to_str[idx] for idx in tokens if 0 <= idx < len(self._id_to_str))


@lru_cache(maxsize=2)
def get_token_encoder(encoding_name: str = "cl100k_base") -> TokenEncoder:
    """Return cached tiktoken Encoding instance, falling back safely if offline."""
    try:
        return tiktoken.get_encoding(encoding_name)
    except (requests.exceptions.RequestException, OSError, ValueError) as exc:
        logger.warning(
            "Unable to load tiktoken encoding '%s' (%s); using offline fallback.",
            encoding_name,
            type(exc).__name__,
        )
        return _OfflineWordPieceEncoder()


def count_tokens(text: str, encoding_name: str = "cl100k_base") -> int:
    """Count token length of text for chunking and prompt budgeting."""
    if not text:
        return 0
    return len(get_token_encoder(encoding_name).encode(text))


def decode_tokens(tokens: list[int], encoding_name: str = "cl100k_base") -> str:
    """Decode token sequence back into text."""
    return get_token_encoder(encoding_name).decode(tokens)


def encode_tokens(text: str, encoding_name: str = "cl100k_base") -> list[int]:
    """Encode text into token IDs."""
    return get_token_encoder(encoding_name).encode(text)
