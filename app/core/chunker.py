"""Simple paragraph-aware chunking for Drive docs and Slack channel transcripts —
these are prose/chat text, not contracts or code, so a lighter chunking strategy than
the other projects' clause/AST-aware chunkers is the right amount of engineering here.
The one non-negotiable requirement: every chunk carries its source doc_id, because
that's the join key the permission filter needs at query time."""
from __future__ import annotations
from dataclasses import dataclass

from app.core.permissions import Document


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    text: str


def chunk_document(doc: Document, max_chars: int = 1000) -> list[Chunk]:
    paragraphs = [p.strip() for p in doc.content.split("\n\n") if p.strip()]
    if not paragraphs:
        paragraphs = [doc.content.strip()]

    chunks = []
    buffer = ""
    idx = 0
    for para in paragraphs:
        if buffer and len(buffer) + len(para) > max_chars:
            chunks.append(Chunk(chunk_id=f"{doc.doc_id}::{idx}", doc_id=doc.doc_id, text=buffer.strip()))
            idx += 1
            buffer = ""
        buffer += ("\n\n" if buffer else "") + para
    if buffer.strip():
        chunks.append(Chunk(chunk_id=f"{doc.doc_id}::{idx}", doc_id=doc.doc_id, text=buffer.strip()))

    return chunks
