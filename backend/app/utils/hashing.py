"""Cryptographic hashing and deterministic ID utilities."""

import hashlib
import re


def compute_sha256(data: bytes) -> str:
    """Return lowercase hexadecimal SHA-256 digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def slugify_document_id(filename: str) -> str:
    """Convert a policy filename into a deterministic URL/OData-safe document ID."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", filename.strip().lower()).strip("-")
    return cleaned or "unnamed-document"
