"""Token-aware recursive text chunker preserving page and section metadata."""

from app.models.domain import DocumentChunk, DocumentMetadata, ExtractedSegment
from app.utils.tokens import count_tokens, decode_tokens, encode_tokens


class TextChunker:
    """Splits ExtractedSegments into overlapping token-bounded DocumentChunks."""

    def __init__(self, chunk_size_tokens: int = 500, overlap_tokens: int = 75) -> None:
        if overlap_tokens >= chunk_size_tokens:
            raise ValueError("overlap_tokens must be strictly smaller than chunk_size_tokens.")
        self._chunk_size = chunk_size_tokens
        self._overlap = overlap_tokens

    def chunk_segments(
        self,
        segments: list[ExtractedSegment],
        meta: DocumentMetadata,
    ) -> list[DocumentChunk]:
        """Chunk extracted segments while keeping each chunk tied to its source page/section."""
        chunks: list[DocumentChunk] = []
        chunk_counter = 0

        for segment in segments:
            pieces = self._split_text(segment.text)
            for piece in pieces:
                page_tag = f"p{segment.page_number}" if segment.page_number is not None else "p0"
                chunk_id = f"{meta.document_id}_{page_tag}_c{chunk_counter}"
                chunks.append(
                    DocumentChunk(
                        chunk_id=chunk_id,
                        meta=meta,
                        section_title=segment.section_title,
                        page_number=segment.page_number,
                        chunk_index=chunk_counter,
                        content=piece,
                    )
                )
                chunk_counter += 1

        return chunks

    def _split_text(self, text: str) -> list[str]:
        """Split text by paragraphs first, then sliding token windows with overlap."""
        if count_tokens(text) <= self._chunk_size:
            return [text]

        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        units: list[str] = []
        for para in paragraphs:
            if count_tokens(para) <= self._chunk_size:
                units.append(para)
            else:
                units.extend(self._split_long_unit_by_tokens(para))

        return self._pack_units_with_overlap(units)

    def _split_long_unit_by_tokens(self, text: str) -> list[str]:
        """Fallback token-window splitter for single oversized paragraphs/tables."""
        token_ids = encode_tokens(text)
        step = self._chunk_size - self._overlap
        windows: list[str] = []
        for start in range(0, len(token_ids), step):
            window = decode_tokens(token_ids[start : start + self._chunk_size]).strip()
            if window:
                windows.append(window)
            if start + self._chunk_size >= len(token_ids):
                break
        return windows

    def _pack_units_with_overlap(self, units: list[str]) -> list[str]:
        """Pack smaller units up to chunk_size, carrying trailing overlap into next chunk."""
        packed: list[str] = []
        current: list[str] = []
        current_tokens = 0

        for unit in units:
            unit_tokens = count_tokens(unit)
            if current and current_tokens + unit_tokens > self._chunk_size:
                chunk_text = "\n\n".join(current)
                packed.append(chunk_text)
                overlap_text = self._trailing_overlap(chunk_text)
                current = [overlap_text] if overlap_text else []
                current_tokens = count_tokens(overlap_text) if overlap_text else 0

            current.append(unit)
            current_tokens += unit_tokens

        if current:
            packed.append("\n\n".join(current))
        return packed

    def _trailing_overlap(self, text: str) -> str:
        """Extract trailing overlap tokens from the end of a completed chunk."""
        if self._overlap <= 0:
            return ""
        tokens = encode_tokens(text)
        if len(tokens) <= self._overlap:
            return text
        return decode_tokens(tokens[-self._overlap :]).strip()
