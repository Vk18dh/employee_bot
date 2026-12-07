"""Token-budgeted XML context construction from retrieved HR policy chunks."""

from html import escape

from app.models.domain import RetrievedChunk
from app.utils.tokens import count_tokens


class ContextBuilder:
    """Packs highest-relevance chunks into XML tags within a strict token budget."""

    def __init__(self, max_context_tokens: int = 3500) -> None:
        self._max_tokens = max_context_tokens

    def build(
        self, chunks: list[RetrievedChunk]
    ) -> tuple[str, list[RetrievedChunk]]:
        """Return formatted XML context block and the subset of chunks actually included."""
        if not chunks:
            return "<retrieved_policies>\n</retrieved_policies>", []

        included: list[RetrievedChunk] = []
        blocks: list[str] = []
        used_tokens = count_tokens("<retrieved_policies>\n</retrieved_policies>")

        for idx, chunk in enumerate(chunks, start=1):
            block = _format_excerpt_block(idx, chunk)
            block_tokens = count_tokens(block)
            if included and used_tokens + block_tokens > self._max_tokens:
                break
            if not included and block_tokens > self._max_tokens:
                # Truncate single oversized chunk proportionally instead of dropping all context.
                max_chars = max(400, self._max_tokens * 3)
                truncated_chunk = RetrievedChunk(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    source_filename=chunk.source_filename,
                    section_title=chunk.section_title,
                    page_number=chunk.page_number,
                    effective_date=chunk.effective_date,
                    content=chunk.content[:max_chars],
                    score=chunk.score,
                    reranker_score=chunk.reranker_score,
                )
                block = _format_excerpt_block(idx, truncated_chunk)
                included.append(truncated_chunk)
                blocks.append(block)
                break

            included.append(chunk)
            blocks.append(block)
            used_tokens += block_tokens

        context_xml = "<retrieved_policies>\n" + "\n".join(blocks) + "\n</retrieved_policies>"
        return context_xml, included


def _format_excerpt_block(index: int, chunk: RetrievedChunk) -> str:
    """Render one policy excerpt with escaped attributes and source metadata."""
    attrs = [
        f'index="{index}"',
        f'source="{escape(chunk.source_filename, quote=True)}"',
    ]
    if chunk.page_number is not None:
        attrs.append(f'page="{chunk.page_number}"')
    if chunk.section_title:
        attrs.append(f'section="{escape(chunk.section_title, quote=True)}"')
    if chunk.effective_date:
        attrs.append(f'effective_date="{escape(chunk.effective_date, quote=True)}"')

    attr_str = " ".join(attrs)
    safe_content = chunk.content.replace("</policy_excerpt>", "")
    return f"  <policy_excerpt {attr_str}>\n    {safe_content}\n  </policy_excerpt>"
