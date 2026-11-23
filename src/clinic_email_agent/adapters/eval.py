"""Adapter-side environment for the evaluation runner (T21).

``application/eval`` only knows the ``ContainerFactory`` Protocol; this module
owns the imports from ``adapters`` and performs the one-time seed + KB index of
the template home that every scenario copies.
"""

from __future__ import annotations

from typing import Any

from clinic_email_agent.adapters.container import Container, build_container
from clinic_email_agent.adapters.embeddings.factory import build_embeddings
from clinic_email_agent.adapters.llm.fake import FakeChatModel, load_script
from clinic_email_agent.adapters.llm.heuristic_brain import HeuristicBrain
from clinic_email_agent.adapters.persistence.db import (
    open_connection,
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.repositories import (
    SqlAppointmentRepo,
    SqlPatientRepo,
    SqlSeedStore,
)
from clinic_email_agent.adapters.rag.chunker import load_kb_documents
from clinic_email_agent.adapters.rag.indexer import RagIndexer
from clinic_email_agent.application.services.seeding import seed
from clinic_email_agent.domain.clock import DEMO_NOW


class EvalEnvironment:
    """Compose containers and seed the evaluation template home."""

    def __call__(
        self,
        settings: Any,
        *,
        llm: Any = None,
        clock: Any = None,
    ) -> Container:
        return build_container(settings, llm=llm, clock=clock)

    def model(
        self,
        *,
        provider: str,
        script: str | None,
        scripts_dir: Any,
    ) -> Any:
        """Build the per-scenario chat model without leaking adapters into application."""
        if script is not None:
            path = scripts_dir / f"{script}.yaml"
            if not path.is_file():
                raise FileNotFoundError(f"missing fake-model script: {path}")
            return FakeChatModel(
                script=load_script(path),
                fallback=HeuristicBrain(now=DEMO_NOW),
            )
        if provider == "fake":
            return FakeChatModel(fallback=HeuristicBrain(now=DEMO_NOW))
        return None

    def seed(self, settings: Any) -> None:
        """Create the business database and both KB indexes in ``settings.home``."""
        settings.ensure_directories()
        engine = open_engine(settings.db_path)
        try:
            run_migrations(engine)
            sessions = session_factory(engine)
            seed(
                store=SqlSeedStore(sessions),
                patients=SqlPatientRepo(sessions),
                appointments=SqlAppointmentRepo(sessions),
            )
        finally:
            engine.dispose()
        connection, _vec = open_connection(str(settings.db_path))
        try:
            indexer = RagIndexer(connection, build_embeddings(settings))
            documents = load_kb_documents()
            indexer.index([doc for doc in documents if doc.scope == "public"], scope="public")
            indexer.index([doc for doc in documents if doc.scope == "internal"], scope="internal")
            connection.commit()
        finally:
            connection.close()


__all__ = ["EvalEnvironment"]
