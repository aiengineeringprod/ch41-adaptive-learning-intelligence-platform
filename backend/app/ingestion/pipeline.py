"""Document ingestion pipeline: load -> normalise -> dedupe -> chunk -> scan -> embed -> pgvector.

Stages are explicit so each can be unit-tested. Ingested text is UNTRUSTED: it is stored as data,
scanned for prompt-injection markers (flag only, never executed), and returned to callers wrapped
in untrusted-content delimiters. Ingestion is idempotent per (tenant, sha256 of normalised text).
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.telemetry import tracer
from app.db.models import ContentChunk, ContentDocument
from app.embeddings.embedder import Embedder

CHUNK_SIZE = 600
CHUNK_OVERLAP = 80
MAX_CHUNKS = 400
INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"ignore (all |any |the )?(previous|prior|above) (instructions|prompts?)",
        r"disregard .{0,40}instructions",
        r"reveal .{0,40}(answer key|answers?)",
        r"system prompt",
        r"you are now",
        r"</?(system|assistant)>",
    )
]


@dataclass(frozen=True)
class LoadedDocument:
    title: str
    source_uri: str
    document_type: str
    text: str
    source_time: datetime | None


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def content_sha256(text: str) -> str:
    return hashlib.sha256(normalise(text).encode("utf-8")).hexdigest()


def chunk(text: str) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP, separators=["\n\n", "\n", ". ", " ", ""]
    )
    pieces = [p for p in splitter.split_text(normalise(text)) if p.strip()]
    if len(pieces) > MAX_CHUNKS:
        raise ValueError(f"document produces {len(pieces)} chunks; limit is {MAX_CHUNKS}")
    return pieces


def scan_untrusted(text: str) -> bool:
    """Heuristic prompt-injection flag. A flag is evidence for reviewers, not a security boundary."""
    return any(p.search(text) for p in INJECTION_PATTERNS)


async def ingest(
    session: AsyncSession,
    *,
    tenant_id: str,
    doc: LoadedDocument,
    embedder: Embedder,
) -> tuple[ContentDocument, bool]:
    """Returns (document, duplicate). Duplicate content is not re-embedded."""
    with tracer.start_as_current_span("ingestion.ingest"):
        digest = content_sha256(doc.text)
        existing = (
            await session.execute(
                select(ContentDocument).where(
                    ContentDocument.tenant_id == tenant_id, ContentDocument.content_sha256 == digest
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing, True
        pieces = chunk(doc.text)
        with tracer.start_as_current_span("ingestion.embed"):
            vectors = await embedder.embed(pieces)
        record = ContentDocument(
            tenant_id=tenant_id,
            title=doc.title,
            source_uri=doc.source_uri,
            document_type=doc.document_type,
            content_sha256=digest,
            chunk_count=len(pieces),
            source_time=doc.source_time,
        )
        session.add(record)
        await session.flush()
        for idx, (text, vec) in enumerate(zip(pieces, vectors)):
            session.add(
                ContentChunk(
                    tenant_id=tenant_id,
                    document_id=record.id,
                    chunk_index=idx,
                    text=text,
                    suspicious=scan_untrusted(text),
                    embedding=vec,
                )
            )
        await session.flush()
        return record, False


async def search(session: AsyncSession, *, tenant_id: str, query: str, k: int, embedder: Embedder) -> list[dict]:
    """Cosine-distance nearest neighbours inside the tenant boundary (pgvector)."""
    [qvec] = await embedder.embed([normalise(query)])
    distance = ContentChunk.embedding.cosine_distance(qvec)
    stmt = (
        select(ContentChunk, ContentDocument.title, distance.label("distance"))
        .join(ContentDocument, ContentDocument.id == ContentChunk.document_id)
        .where(ContentChunk.tenant_id == tenant_id)
        .order_by(distance)
        .limit(k)
    )
    hits = []
    for chunk_row, title, dist in (await session.execute(stmt)).all():
        hits.append(
            {
                "chunk_id": chunk_row.id,
                "document_id": chunk_row.document_id,
                "title": title,
                "chunk_index": chunk_row.chunk_index,
                "text": chunk_row.text,
                "score": round(1.0 - float(dist), 4),
                "suspicious": chunk_row.suspicious,
            }
        )
    return hits


def as_uuid(value: str | UUID) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))
