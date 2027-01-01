"""Deterministic heading-aware chunking with bounded overlap."""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Chunk:
    heading: str
    text: str
    index: int

def chunk_document(markdown: str, max_chars: int = 650, overlap_chars: int = 90) -> list[Chunk]:
    if not (150 <= max_chars <= 4000 and 0 <= overlap_chars < max_chars // 2):
        raise ValueError('Invalid chunk bounds')
    heading = 'Overview'
    chunks: list[Chunk] = []
    # Heading semantics remain in each passage, including overlapped windows.
    sections: list[tuple[str,str]] = []
    body: list[str] = []
    for line in markdown.splitlines():
        hit = re.match(r'^#{1,6}\s+(.+)$', line.strip())
        if hit:
            if body and ''.join(body).strip():
                sections.append((heading, '\n'.join(body).strip()))
            heading = hit.group(1).strip()
            body = []
        else:
            body.append(line)
    if body and ''.join(body).strip():
        sections.append((heading, '\n'.join(body).strip()))
    for section_heading, text in sections:
        cursor = 0
        while cursor < len(text):
            end = min(len(text), cursor + max_chars)
            if end < len(text):
                boundary = text.rfind(' ', cursor + max_chars // 2, end)
                if boundary != -1: end = boundary + 1
            piece = text[cursor:end].strip()
            if piece: chunks.append(Chunk(section_heading, piece, len(chunks)))
            if end >= len(text): break
            cursor = max(cursor + 1, end - overlap_chars)
    return chunks
