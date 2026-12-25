"""Document loader for AeroGuard AI policy knowledge base."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

URL_PATTERN = re.compile(r"https?://[^\s<>\"']+")


def _extract_urls(text: str) -> list[str]:
    """Return deduplicated HTTP(S) URLs found in a policy document."""
    urls = [match.rstrip(".,;)") for match in URL_PATTERN.findall(text)]
    return list(dict.fromkeys(urls))


def _extract_metadata(content: str) -> dict[str, Any]:
    """Extract lightweight metadata fields (airline, document_type, region, official_urls)."""
    metadata: dict[str, Any] = {
        "official_urls": _extract_urls(content),
    }

    for field, key in (
        ("Airline", "airline"),
        ("Document type", "document_type"),
        ("Region", "region"),
    ):
        match = re.search(rf"(?im)^\s*{re.escape(field)}\s*:\s*(.+?)\s*$", content)
        if match:
            metadata[key] = match.group(1).strip()

    return metadata


def load_policy_documents(policy_dir: str | Path | None = None) -> list[dict[str, Any]]:
    """Load policy text documents (.txt and .md) from data/policies or a custom directory."""
    if policy_dir is None:
        project_root = Path(__file__).resolve().parent.parent
        policy_folder = project_root / "data" / "policies"
    else:
        policy_folder = Path(policy_dir)

    documents: list[dict[str, Any]] = []
    if not policy_folder.exists():
        logger.warning("Policy folder not found: %s", policy_folder)
        return documents

    files = sorted(
        list(policy_folder.glob("*.txt")) + list(policy_folder.glob("*.md")),
        key=lambda p: p.name.lower(),
    )

    for file_path in files:
        try:
            content = file_path.read_text(encoding="utf-8")
            if content.strip():
                meta = _extract_metadata(content)
                documents.append(
                    {
                        "source": file_path.name,
                        "path": str(file_path),
                        "content": content,
                        **meta,
                    }
                )
        except OSError as error:
            logger.warning("Could not read %s: %s", file_path.name, error)

    return documents
