"""Concrete SQLAlchemy repositories, re-exported for the container."""

from __future__ import annotations

from clinic_email_agent.adapters.persistence.repositories.audit import SqlAuditRepo
from clinic_email_agent.adapters.persistence.repositories.drafts import (
    SqlAnalysisRepo,
    SqlDraftRepo,
)
from clinic_email_agent.adapters.persistence.repositories.mail import (
    SqlAccountRepo,
    SqlMessageRepo,
)
from clinic_email_agent.adapters.persistence.repositories.patients import (
    SqlAppointmentRepo,
    SqlPatientRepo,
)
from clinic_email_agent.adapters.persistence.repositories.platform import (
    SqlAutoSendLogRepo,
    SqlEvalRepo,
    SqlSettingsRepo,
    SqlTraceRepo,
    SqlUserRepo,
)
from clinic_email_agent.adapters.persistence.repositories.seed import SqlSeedStore
from clinic_email_agent.adapters.persistence.repositories.threads import SqlThreadRepo
from clinic_email_agent.adapters.persistence.repositories.tickets import SqlTicketRepo

__all__ = [
    "SqlAccountRepo",
    "SqlAnalysisRepo",
    "SqlAppointmentRepo",
    "SqlAuditRepo",
    "SqlAutoSendLogRepo",
    "SqlDraftRepo",
    "SqlEvalRepo",
    "SqlMessageRepo",
    "SqlPatientRepo",
    "SqlSeedStore",
    "SqlSettingsRepo",
    "SqlThreadRepo",
    "SqlTicketRepo",
    "SqlTraceRepo",
    "SqlUserRepo",
]
