"""``clinic-mail kb``: index, search and inspect the knowledge base (T11)."""

from __future__ import annotations

import sqlite3
from typing import cast

import typer
from rich.console import Console
from rich.table import Table

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.embeddings.fake import FakeEmbeddings
from clinic_email_agent.adapters.embeddings.ollama import OllamaEmbeddings
from clinic_email_agent.adapters.embeddings.openai import OpenAIEmbeddings
from clinic_email_agent.adapters.persistence.db import open_connection, open_engine, run_migrations
from clinic_email_agent.adapters.rag.chunker import load_kb_documents
from clinic_email_agent.adapters.rag.indexer import RagIndexer
from clinic_email_agent.adapters.rag.search import KnowledgeBase, OperatorKnowledge
from clinic_email_agent.application.ports.embeddings import EmbeddingPort
from clinic_email_agent.application.ports.knowledge import KnowledgePort, Scope
from clinic_email_agent.domain.errors import LlmError

kb_app = typer.Typer(help="Index, search and inspect the bundled knowledge base.")
console = Console(width=200)

_PROVIDERS = frozenset({"fake", "ollama", "openai"})


def _open_connection(settings: AgentSettings) -> sqlite3.Connection:
    settings.ensure_directories()
    engine = open_engine(settings.db_path)
    run_migrations(engine)
    engine.dispose()
    connection, _vec_ok = open_connection(str(settings.db_path))
    return connection


def _embedder(settings: AgentSettings, provider: str, *, dim: int = 0) -> EmbeddingPort:
    if provider == "fake":
        return FakeEmbeddings(dim=dim or 256)
    if provider == "ollama":
        return OllamaEmbeddings(model=settings.embed_model, base_url=settings.ollama_url)
    if provider == "openai":
        key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
        if not key:
            raise LlmError("OPENAI_API_KEY is not configured")
        base_url = (
            f"{settings.openai_base_url.rstrip('/')}/embeddings"
            if settings.openai_base_url
            else "https://api.openai.com/v1/embeddings"
        )
        return OpenAIEmbeddings(
            model=settings.openai_embed_model,
            api_key=key,
            base_url=base_url,
        )
    raise LlmError(f"unknown embedding provider: {provider}")


def _stored_meta(connection: sqlite3.Connection, scope: Scope) -> dict[str, str]:
    rows = connection.execute(
        "SELECT key, value FROM kb_meta WHERE key LIKE ?", (f"%:{scope}",)
    ).fetchall()
    return {str(key).rsplit(":", 1)[0]: str(value) for key, value in rows}


def _embedder_from_meta(
    settings: AgentSettings, meta: dict[str, str], *, dim: int = 0
) -> EmbeddingPort:
    stored_id = meta.get("embedder", "")
    if stored_id.startswith("fake:"):
        return FakeEmbeddings(dim=int(meta.get("dim", "0") or dim or 256))
    if stored_id.startswith("ollama:"):
        model = stored_id.removeprefix("ollama:").rsplit(":", 1)[0]
        return OllamaEmbeddings(model=model or settings.embed_model, base_url=settings.ollama_url)
    if stored_id.startswith("openai:"):
        model = stored_id.removeprefix("openai:").rsplit(":", 1)[0]
        key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
        if not key:
            raise LlmError("OPENAI_API_KEY is not configured")
        base_url = (
            f"{settings.openai_base_url.rstrip('/')}/embeddings"
            if settings.openai_base_url
            else "https://api.openai.com/v1/embeddings"
        )
        return OpenAIEmbeddings(
            model=model or settings.openai_embed_model,
            api_key=key,
            base_url=base_url,
        )
    raise LlmError("knowledge base is not indexed; run 'clinic-mail kb index' first")


@kb_app.command("index")
def index_command(
    embed: str | None = typer.Option(
        None, "--embed", help="Embedding provider: fake, ollama or openai."
    ),
    scope: str = typer.Option("both", "--scope", help="Scope: public, internal or both."),
) -> None:
    """Index the bundled KB into FTS5 and the configured vector backend."""
    if embed is not None and embed not in _PROVIDERS:
        raise typer.BadParameter("embed must be fake, ollama or openai")
    if scope not in {"public", "internal", "both"}:
        raise typer.BadParameter("scope must be public, internal or both")
    settings = AgentSettings()
    provider = embed or settings.embed_provider
    connection = _open_connection(settings)
    try:
        embedder = _embedder(settings, provider)
        indexer = RagIndexer(connection, embedder)
        documents = load_kb_documents()
        counts: dict[str, int] = {}
        scopes = ("public", "internal") if scope == "both" else (scope,)
        for name in scopes:
            selected = [document for document in documents if document.scope == name]
            if selected:
                counts[name] = indexer.index(selected, scope=cast(Scope, name))
        total = sum(counts.values())
        parts = ", ".join(f"{name} {count}" for name, count in counts.items())
        typer.echo(f"Indexed {total} chunks ({parts}) with {embedder.id} using {indexer.backend}")
    except LlmError as error:
        typer.echo(f"Knowledge indexing failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    finally:
        connection.close()


@kb_app.command("search")
def search_command(
    query: str = typer.Argument(..., help="Spanish natural-language query."),
    scope: str = typer.Option("public", "--scope", help="Scope: public or internal."),
    k: int = typer.Option(5, "--k", min=1, max=20, help="Number of chunks to return."),
) -> None:
    """Search the indexed knowledge base and print the fused ranking."""
    if scope not in {"public", "internal"}:
        raise typer.BadParameter("scope must be public or internal")
    settings = AgentSettings()
    connection = _open_connection(settings)
    try:
        meta = _stored_meta(connection, cast(Scope, scope))
        if not meta:
            typer.echo("Knowledge base is not indexed; run 'clinic-mail kb index' first", err=True)
            raise typer.Exit(code=1)
        embedder = _embedder_from_meta(settings, meta)
        knowledge: KnowledgePort = (
            KnowledgeBase(connection, embedder)
            if scope == "public"
            else OperatorKnowledge(connection, embedder)
        )
        results = knowledge.search(query, k=k)
    except LlmError as error:
        typer.echo(f"Knowledge search failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    finally:
        connection.close()

    if not results:
        typer.echo("No results")
        return
    table = Table(title=f"Knowledge search · {scope}")
    table.add_column("#", justify="right")
    table.add_column("Document", style="bold")
    table.add_column("Heading")
    table.add_column("RRF", justify="right")
    table.add_column("BM25", justify="right")
    table.add_column("Vector", justify="right")
    for rank, result in enumerate(results, start=1):
        table.add_row(
            str(rank),
            result.doc_id,
            result.heading,
            f"{result.norm_rrf:.3f}",
            f"{result.scores.get('bm25', 0.0):.3f}",
            f"{result.scores.get('vector', 0.0):.3f}",
        )
    console.print(table)


@kb_app.command("stats")
def stats_command() -> None:
    """Print document/chunk counts, backend and embedder id."""
    settings = AgentSettings()
    connection = _open_connection(settings)
    try:
        table = Table(title="Knowledge base")
        table.add_column("Scope")
        table.add_column("Documents", justify="right")
        table.add_column("Chunks", justify="right")
        table.add_column("Embedder")
        table.add_column("Dim", justify="right")
        table.add_column("Backend")
        for scope in ("public", "internal"):
            docs = connection.execute(
                "SELECT COUNT(*) FROM kb_documents WHERE scope = ?", (scope,)
            ).fetchone()
            chunks = connection.execute(
                "SELECT COUNT(*) FROM kb_chunks WHERE scope = ?", (scope,)
            ).fetchone()
            meta = _stored_meta(connection, scope)
            table.add_row(
                scope,
                str(int(docs[0]) if docs else 0),
                str(int(chunks[0]) if chunks else 0),
                meta.get("embedder", "—"),
                meta.get("dim", "—"),
                meta.get("backend", "—"),
            )
        console.print(table)
    finally:
        connection.close()


__all__ = ["kb_app"]
