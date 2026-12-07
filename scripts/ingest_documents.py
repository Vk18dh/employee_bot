"""CLI script to ingest sample_documents/ or Azure Blob Storage policies."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.config.settings import get_settings  # pylint: disable=wrong-import-position
from app.core.logging import configure_logging, get_logger  # pylint: disable=wrong-import-position
from app.ingestion.blob_storage import BlobStorageClient  # pylint: disable=wrong-import-position
from app.ingestion.embedder import EmbeddingClient  # pylint: disable=wrong-import-position
from app.ingestion.extractors import SUPPORTED_EXTENSIONS  # pylint: disable=wrong-import-position
from app.ingestion.pipeline import IngestionPipeline  # pylint: disable=wrong-import-position
from app.ingestion.search_indexer import SearchIndexer  # pylint: disable=wrong-import-position

logger = get_logger("scripts.ingest_documents")


def _infer_category(filename: str) -> str:
    """Infer policy_category metadata from synthetic filename conventions."""
    lower = filename.lower()
    if "leave" in lower or "attendance" in lower:
        return "leave"
    if "holiday" in lower:
        return "holidays"
    if "remote" in lower or "benefit" in lower:
        return "benefits"
    if "conduct" in lower or "ethics" in lower:
        return "conduct"
    return "general"


def main() -> int:
    """Run ingestion from local directory (--local-dir) or private Azure Blob Storage."""
    parser = argparse.ArgumentParser(description="Ingest HR policy documents into Azure AI Search.")
    parser.add_argument(
        "--source",
        choices=["blob", "local"],
        default="local",
        help="Read documents from local sample_documents/ or existing blobs.",
    )
    parser.add_argument(
        "--local-dir",
        default=str(Path(__file__).resolve().parent.parent / "sample_documents"),
        help="Local folder path when --source=local.",
    )
    parser.add_argument(
        "--force", action="store_true", help="Force re-indexing even if hash matches."
    )
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    blob_client = BlobStorageClient(settings)
    pipeline = IngestionPipeline(
        settings=settings,
        blob_client=blob_client,
        embedder=EmbeddingClient(settings),
        indexer=SearchIndexer(settings),
    )

    if args.source == "blob":
        results = pipeline.ingest_from_blob(force_reindex=args.force)
    else:
        results = []
        for path in sorted(Path(args.local_dir).iterdir()):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            raw_bytes = path.read_bytes()
            category = _infer_category(path.name)
            if settings.is_blob_configured():
                blob_client.upload_blob(
                    path.name,
                    raw_bytes,
                    metadata={"policy_category": category, "effective_date": "2026-01-01"},
                )
            results.append(
                pipeline.ingest_bytes(
                    filename=path.name,
                    raw_bytes=raw_bytes,
                    policy_category=category,
                    effective_date="2026-01-01",
                    force_reindex=args.force,
                )
            )

    for item in results:
        logger.info(
            "document=%s status=%s indexed=%d deleted=%d error=%s",
            item.source_filename,
            item.status,
            item.chunks_indexed,
            item.chunks_deleted,
            item.error_message or "none",
        )
    return 1 if any(item.status == "failed" for item in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
