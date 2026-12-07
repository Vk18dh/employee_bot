"""CLI script to create or update the Azure AI Search HR policy index."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.config.settings import get_settings  # pylint: disable=wrong-import-position
from app.core.logging import configure_logging, get_logger  # pylint: disable=wrong-import-position
from app.ingestion.search_indexer import SearchIndexer  # pylint: disable=wrong-import-position

logger = get_logger("scripts.create_search_index")


def main() -> int:
    """Ensure the Azure AI Search index schema exists."""
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    indexer = SearchIndexer(settings)
    indexer.ensure_index_exists()
    logger.info("Azure AI Search index '%s' is ready.", settings.AZURE_SEARCH_INDEX_NAME)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
