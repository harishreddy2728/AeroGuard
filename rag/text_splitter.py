"""Section-aware text splitting for AeroGuard AI policy documents."""

from __future__ import annotations

import re
from typing import Any

NUMBERED_HEADING_RE = re.compile(r"^\d+\.\s+[A-Z][A-Z0-9\s\-/&(),]+$")
COLON_HEADING_RE = re.compile(r"^[A-Z][A-Z0-9\s\-/&()]{3,}:$")
BANNER_LINE_RE = re.compile(r"^={5,}$|^-{5,}$")

# Short metadata labels that belong inside a section rather than starting a new one.
NON_SECTION_LABELS = {"URL:", "SOURCE:", "SOURCE 1:", "SOURCE 2:", "IMPORTANT:"}


def split_text(text: str, chunk_size: int = 160, overlap: int = 30) -> list[str]:
    """Divide text into smaller overlapping word chunks."""
    if chunk_size <= 0:
        raise ValueError("Chunk size must be greater than zero.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Overlap must be between 0 and chunk_size.")

    words = text.split()
    if not words:
        return []

    chunks: list[str] = []
    start = 0

    while start < len(words):
        end = start + chunk_size
        chunk = " ".join(words[start:end])
        if chunk.strip():
            chunks.append(chunk)
        if end >= len(words):
            break
        start += chunk_size - overlap

    return chunks


def _is_section_heading(line: str, prev_line: str = "") -> bool:
    """Detect structured section headings inside policy reference documents."""
    stripped = line.strip()
    if not stripped or stripped in NON_SECTION_LABELS:
        return False
    if BANNER_LINE_RE.match(prev_line.strip()) and len(stripped) >= 4:
        return True
    if NUMBERED_HEADING_RE.match(stripped):
        return True
    if COLON_HEADING_RE.match(stripped) and len(stripped) <= 60:
        return True
    return False


def _split_into_sections(text: str) -> list[tuple[str, str]]:
    """Split a policy document into (section_title, section_text) tuples."""
    lines = text.splitlines()
    sections: list[tuple[str, str]] = []
    current_title = "Overview"
    current_lines: list[str] = []

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if BANNER_LINE_RE.match(stripped):
            continue

        prev_line = lines[idx - 1] if idx > 0 else ""
        if _is_section_heading(stripped, prev_line) and current_lines:
            body = "\n".join(current_lines).strip()
            if body:
                sections.append((current_title, body))
            current_title = stripped.rstrip(":")
            current_lines = [stripped]
        else:
            if _is_section_heading(stripped, prev_line) and current_title == "Overview":
                current_title = stripped.rstrip(":")
            current_lines.append(line)

    tail = "\n".join(current_lines).strip()
    if tail:
        sections.append((current_title, tail))

    return sections


def split_documents(
    documents: list[dict[str, Any]],
    chunk_size: int = 160,
    overlap: int = 30,
) -> list[dict[str, Any]]:
    """Split loaded policy documents into cohesive, citation-ready chunks."""
    all_chunks: list[dict[str, Any]] = []

    for document in documents:
        source = document["source"]
        official_urls = list(document.get("official_urls") or [])
        airline = document.get("airline")
        document_type = document.get("document_type")

        sections = _split_into_sections(document["content"])
        chunk_id = 0

        for section_title, section_text in sections:
            sub_chunks = split_text(section_text, chunk_size=chunk_size, overlap=overlap)
            for chunk_text in sub_chunks:
                all_chunks.append(
                    {
                        "source": source,
                        "chunk_id": chunk_id,
                        "section": section_title,
                        "content": chunk_text,
                        "official_urls": official_urls,
                        "airline": airline,
                        "document_type": document_type,
                    }
                )
                chunk_id += 1

    return all_chunks
