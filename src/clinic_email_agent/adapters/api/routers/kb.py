"""Knowledge-base inspection and internal protocol search (S44, D12)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from clinic_email_agent.adapters.api.deps import (
    COMMON_ROLES,
    get_container,
    require_roles,
)
from clinic_email_agent.adapters.api.schemas import (
    KbDocumentList,
    KbDocumentOut,
    RetrievedList,
    RetrievedOut,
)
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.adapters.rag.chunker import load_kb_documents

router = APIRouter(tags=["kb"])


@router.get("/kb/documents", response_model=KbDocumentList)
def list_documents(
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> KbDocumentList:
    """Public knowledge-base documents (the internal protocol is never listed)."""
    documents = [doc for doc in load_kb_documents() if doc.scope == "public"]
    return KbDocumentList(
        items=[
            KbDocumentOut(
                id=doc.doc_id,
                title=doc.title,
                version=doc.version,
                updated=doc.updated.isoformat(),
                classification=doc.classification,
                chunks=len(doc.chunks),
            )
            for doc in documents
        ]
    )


@router.get("/kb/internal/search", response_model=RetrievedList)
def search_internal(
    q: str = Query(min_length=1, max_length=300),
    k: int = Query(default=5, ge=1, le=10),
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> RetrievedList:
    """Operator-only search over the internal reception protocol."""
    results = container.operator_knowledge.search(q, k=k)
    return RetrievedList(
        items=[
            RetrievedOut(
                chunk_id=item.chunk_id,
                doc_id=item.doc_id,
                title=item.title,
                version=item.version,
                heading=item.heading,
                text=item.text,
                scope=item.scope,
                scores=item.scores,
                norm_rrf=item.norm_rrf,
            )
            for item in results
        ],
        degraded=container.operator_knowledge.degraded,
    )


__all__ = ["router"]
