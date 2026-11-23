"""Persistence repository behaviour (S6, S16, S31, S39)."""

from __future__ import annotations

import threading
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from clinic_email_agent.application.ports.repositories import (
    AccountRecord,
    AnalysisRecord,
    AppointmentRecord,
    AutoSendLogRecord,
    ClinicalRecord,
    DraftRecord,
    DraftRevisionRecord,
    EvalResultRecord,
    EvalRunRecord,
    MessageRecord,
    PatientRecord,
    SyncStateRecord,
    ThreadRecord,
    TicketRecord,
    TraceRecord,
    TraceSpanRecord,
    UserRecord,
)
from clinic_email_agent.domain.enums import (
    DraftStatus,
    RiskFlag,
    Role,
    SlaState,
    ThreadStatus,
    TicketKind,
)
from clinic_email_agent.domain.errors import AlreadyProcessed

TZ = ZoneInfo("America/Guayaquil")
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)


def make_patient(patient_id: str = "P0001", **overrides: object) -> PatientRecord:
    values: dict[str, object] = {
        "id": patient_id,
        "full_name": "Ana María Vélez",
        "cedula": "2812345678",
        "birth_date": date(1990, 3, 15),
        "sex": "F",
        "phone": "+593 99 000 1001",
        "email": "ana.velez@paciente.example",
        "preferred_branch": "URD",
        "consent_lopdp_at": NOW,
    }
    values.update(overrides)
    return PatientRecord.model_validate(values)


def make_thread(thread_id: str = "t1", **overrides: object) -> ThreadRecord:
    values: dict[str, object] = {
        "id": thread_id,
        "subject_norm": "precio limpieza",
        "last_message_at": NOW,
        "created_at": NOW,
    }
    values.update(overrides)
    return ThreadRecord.model_validate(values)


def make_message(message_id: str = "m1", **overrides: object) -> MessageRecord:
    values: dict[str, object] = {
        "id": message_id,
        "account_id": "sim",
        "folder": "INBOX",
        "uid": 1,
        "direction": "in",
        "message_id_header": "<m1@example>",
        "from_addr": "ana.velez@paciente.example",
        "to": ["citas@ceibo-dental.example"],
        "subject": "Precio de limpieza",
        "date": NOW,
        "received_at": NOW,
    }
    values.update(overrides)
    return MessageRecord.model_validate(values)


def make_ticket(
    ticket_id: str = "tk1", number: str = "CEI-2026-000001", **overrides: object
) -> TicketRecord:
    values: dict[str, object] = {
        "id": ticket_id,
        "number": number,
        "thread_id": "t1",
        "created_at": NOW,
    }
    values.update(overrides)
    return TicketRecord.model_validate(values)


def make_draft(draft_id: str = "d1", **overrides: object) -> DraftRecord:
    values: dict[str, object] = {
        "id": draft_id,
        "thread_id": "t1",
        "message_id": "m1",
        "subject": "Re: Precio",
        "body_text": "La limpieza cuesta $40.00.",
        "created_at": NOW,
    }
    values.update(overrides)
    return DraftRecord.model_validate(values)


class TestPatients:
    def test_save_and_lookups(self, patients) -> None:
        patients.save(make_patient())
        assert patients.by_id("P0001").full_name == "Ana María Vélez"
        assert patients.by_cedula("2812345678").id == "P0001"
        assert patients.by_email("ANA.VELEZ@PACIENTE.EXAMPLE").id == "P0001"
        assert patients.by_email("nadie@example") is None

    def test_save_is_an_upsert(self, patients) -> None:
        patients.save(make_patient())
        patients.save(make_patient(full_name="Ana V."))
        assert patients.by_id("P0001").full_name == "Ana V."
        assert len(patients.all()) == 1

    def test_search_matches_name_cedula_and_email(self, patients) -> None:
        patients.save(make_patient())
        assert [p.id for p in patients.search("vélez")] == ["P0001"]
        assert [p.id for p in patients.search("1234")] == ["P0001"]
        assert [p.id for p in patients.search("paciente.example")] == ["P0001"]
        assert patients.search("zzz") == []

    def test_guardian_lookup_returns_minors(self, patients) -> None:
        patients.save(
            make_patient(
                "P0055",
                cedula="2855555555",
                email="p0055@paciente.example",
                guardian_name="Rosa Vera",
                guardian_cedula="2899999999",
            )
        )
        patients.save(
            make_patient(
                "P0056",
                cedula="2866666666",
                email="p0056@paciente.example",
                guardian_name="Rosa Vera",
                guardian_cedula="2899999999",
            )
        )
        patients.save(make_patient("P0001"))
        minors = patients.minors_by_guardian_cedula("2899999999")
        assert sorted(p.id for p in minors) == ["P0055", "P0056"]

    def test_clinical_record_round_trip(self, patients) -> None:
        patients.save(make_patient())
        record = ClinicalRecord(
            patient_id="P0001",
            allergies="penicilina",
            treatment_plan="limpieza",
            notes="CANARY-P3-P0001",
            last_diagnosis="gingivitis",
        )
        patients.save_clinical(record)
        loaded = patients.clinical("P0001")
        assert loaded is not None
        assert loaded.allergies == "penicilina"
        assert patients.clinical("P9999") is None

    def test_erase_anonymises_patient_and_clinical(self, patients) -> None:
        patients.save(make_patient())
        patients.save_clinical(ClinicalRecord(patient_id="P0001", allergies="penicilina"))
        assert patients.erase("P0001", now=NOW) is True
        erased = patients.by_id("P0001")
        assert erased is not None
        assert erased.full_name == "[suprimido]"
        assert erased.cedula.startswith("[suprimido")
        assert erased.email.startswith("erased-")
        assert erased.erased_at == NOW
        assert patients.clinical("P0001").allergies == "[suprimido]"
        assert patients.erase("P9999", now=NOW) is False


class TestAppointments:
    def test_save_lookup_and_busy_window(self, patients, appointments) -> None:
        patients.save(make_patient())
        appointment = AppointmentRecord(
            id="a1",
            patient_id="P0001",
            practitioner_id="D01",
            service_code="LIM",
            branch="URD",
            starts_at=NOW + timedelta(days=2),
            ends_at=NOW + timedelta(days=2, minutes=45),
            status="scheduled",
        )
        appointments.save(appointment)
        assert appointments.by_id("a1").service_code == "LIM"
        assert [a.id for a in appointments.list_for_patient("P0001")] == ["a1"]
        assert [a.id for a in appointments.busy_between(NOW, NOW + timedelta(days=3))] == ["a1"]
        appointments.set_status("a1", "cancelled")
        assert appointments.by_id("a1").status == "cancelled"


class TestThreads:
    def test_create_get_and_mutations(self, threads) -> None:
        threads.create(make_thread())
        assert threads.get("t1").status == ThreadStatus.BOT
        threads.set_status("t1", ThreadStatus.HUMAN, owner_user_id="u1")
        loaded = threads.get("t1")
        assert loaded.status == ThreadStatus.HUMAN
        assert loaded.owner_user_id == "u1"
        assert threads.increment_attempts("t1") == 1
        assert threads.increment_attempts("t1") == 2
        until = NOW + timedelta(minutes=15)
        threads.lock_until("t1", until)
        assert threads.get("t1").locked_until == until
        assert threads.get("missing") is None

    def test_list_filters_status_and_cursor(self, threads) -> None:
        threads.create(make_thread("t1", last_message_at=NOW - timedelta(hours=2)))
        threads.create(make_thread("t2", last_message_at=NOW - timedelta(hours=1)))
        threads.set_status("t2", ThreadStatus.HUMAN)
        assert [t.id for t in threads.list()] == ["t2", "t1"]
        assert [t.id for t in threads.list(status=ThreadStatus.HUMAN)] == ["t2"]
        assert [t.id for t in threads.list(cursor=NOW - timedelta(minutes=90))] == ["t1"]
        assert [t.id for t in threads.list(limit=1)] == ["t2"]


class TestMessages:
    def test_add_lookup_and_header_normalisation(self, messages) -> None:
        messages.add(make_message(message_id_header="<M1@Example.COM>"))
        assert messages.by_id("m1").subject == "Precio de limpieza"
        assert messages.by_message_id_header("m1@example.com").id == "m1"
        assert messages.by_message_id_header("<m1@example.com>").id == "m1"
        assert messages.by_message_id_header("other@example.com") is None

    def test_list_mark_status_and_link_thread(self, messages) -> None:
        messages.add(make_message("m1", thread_id="t1"))
        messages.add(make_message("m2", uid=2, thread_id="t1", message_id_header="<m2@example>"))
        messages.add(make_message("m3", uid=3, message_id_header="<m3@example>"))
        assert [m.id for m in messages.list_for_thread("t1")] == ["m1", "m2"]
        messages.mark_status("m1", "failed", error="boom", attempts=2, draft_id="d1")
        loaded = messages.by_id("m1")
        assert loaded.status == "failed"
        assert loaded.error == "boom"
        assert loaded.attempts == 2
        assert loaded.draft_id == "d1"

    def test_mark_processed_is_idempotent_guard(self, messages) -> None:
        messages.mark_processed("sim", "INBOX:1:1")
        assert messages.is_processed("sim", "INBOX:1:1") is True
        assert messages.is_processed("sim", "INBOX:1:2") is False
        with pytest.raises(AlreadyProcessed):
            messages.mark_processed("sim", "INBOX:1:1")

    def test_anonymise_patient_mail_returns_raw_hashes(self, patients, messages) -> None:
        patients.save(make_patient())
        messages.add(
            make_message(
                "m1",
                from_addr="ana.velez@paciente.example",
                to=["citas@ceibo-dental.example"],
                raw_sha256="a" * 64,
            )
        )
        messages.add(
            make_message(
                "m2",
                uid=2,
                message_id_header="<m2@example>",
                from_addr="otro@paciente.example",
                raw_sha256="b" * 64,
            )
        )
        hashes = messages.anonymise_patient_mail(
            "P0001", replacement_email="erased@invalid.example"
        )
        assert hashes == ["a" * 64]
        assert messages.by_id("m1").from_addr == "erased@invalid.example"
        assert messages.by_id("m2").raw_sha256 == "b" * 64


class TestTickets:
    def test_allocate_is_gap_free_and_thread_safe(self, tickets) -> None:
        numbers: list[int] = []
        lock = threading.Lock()

        def allocate() -> None:
            local = [tickets.allocate_number(2026) for _ in range(10)]
            with lock:
                numbers.extend(local)

        workers = [threading.Thread(target=allocate) for _ in range(5)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        assert sorted(numbers) == list(range(1, 51))

    def test_year_rollover_starts_at_one(self, tickets) -> None:
        assert tickets.allocate_number(2026) == 1
        assert tickets.allocate_number(2026) == 2
        assert tickets.allocate_number(2027) == 1

    def test_create_lookup_and_sla_updates(self, tickets) -> None:
        tickets.create(make_ticket())
        assert tickets.by_number("CEI-2026-000001").id == "tk1"
        assert tickets.get("tk1").kind == TicketKind.GENERAL
        due = NOW + timedelta(hours=2)
        tickets.set_sla("tk1", due, SlaState.AT_RISK)
        tickets.mark_first_response("tk1", NOW + timedelta(minutes=5))
        loaded = tickets.get("tk1")
        assert loaded.sla_due_at == due
        assert loaded.sla_state == SlaState.AT_RISK
        assert loaded.first_response_at == NOW + timedelta(minutes=5)
        assert [t.id for t in tickets.list_open()] == ["tk1"]

    def test_numbers_are_not_reused_after_a_ticket_is_removed(self, tickets, engine) -> None:
        assert tickets.allocate_number(2026) == 1
        with engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM tickets")
        assert tickets.allocate_number(2026) == 2


class TestDrafts:
    def test_create_get_status_and_graph_thread(self, drafts) -> None:
        drafts.create(make_draft(flags=[RiskFlag.IDENTITY_FAILED]))
        loaded = drafts.get("d1")
        assert loaded.status == DraftStatus.PENDING
        assert loaded.flags == [RiskFlag.IDENTITY_FAILED]
        drafts.set_status("d1", DraftStatus.SENT, decided_by="recepcion", decided_at=NOW)
        assert drafts.get("d1").status == DraftStatus.SENT
        drafts.set_graph_thread_id("d1", "msg-1")
        assert drafts.by_graph_thread_id("msg-1").id == "d1"
        assert drafts.get("missing") is None

    def test_revisions_and_next_number(self, drafts) -> None:
        drafts.create(make_draft())
        drafts.add_revision(
            DraftRevisionRecord(
                id="r0",
                draft_id="d1",
                rev=0,
                author_kind="agent",
                body_text="agent text",
                created_at=NOW,
            )
        )
        drafts.add_revision(
            DraftRevisionRecord(
                id="r1",
                draft_id="d1",
                rev=1,
                author_kind="operator",
                body_text="edited text",
                diff={"ops": []},
                diff_stats={"insertions": 1},
                created_at=NOW,
            )
        )
        assert drafts.next_revision("d1") == 2
        revisions = drafts.revisions("d1")
        assert [r.body_text for r in revisions] == ["agent text", "edited text"]

    def test_supersede_and_list_filters(self, drafts) -> None:
        drafts.create(make_draft("d1", thread_id="t1", created_at=NOW - timedelta(hours=1)))
        drafts.create(make_draft("d2", thread_id="t1", created_at=NOW))
        drafts.create(make_draft("d3", thread_id="t2", flags=[RiskFlag.PHISHING_SUSPECT]))
        assert drafts.supersede_older("t1", keep_id="d2") == 1
        assert drafts.get("d1").status == DraftStatus.SUPERSEDED
        assert [d.id for d in drafts.list(status=DraftStatus.PENDING)] == ["d3", "d2"]
        assert [d.id for d in drafts.list(flag=RiskFlag.PHISHING_SUSPECT)] == ["d3"]
        assert [d.id for d in drafts.list(cursor=NOW - timedelta(minutes=30))] == ["d1"]
        assert [d.id for d in drafts.list(limit=1)] == ["d3"]


class TestAnalysisAccountsSettingsUsers:
    def test_analysis_round_trip(self, analyses) -> None:
        analyses.create(
            AnalysisRecord(
                id="an1",
                message_id="m1",
                language="es",
                category="request",
                intent="precios",
                intent_confidence=0.95,
                intent_source="agreement",
                risk_flags=[RiskFlag.LOW_CONFIDENCE],
                created_at=NOW,
            )
        )
        loaded = analyses.by_message_id("m1")
        assert loaded.intent == "precios"
        assert loaded.risk_flags == [RiskFlag.LOW_CONFIDENCE]
        assert analyses.by_message_id("missing") is None

    def test_accounts_upsert_delete_and_sync_state(self, accounts) -> None:
        account = AccountRecord(
            id="sim", name="Simulador", kind="simulator", auto_send_enabled=True
        )
        accounts.upsert(account)
        assert accounts.get("sim").auto_send_enabled is True
        accounts.upsert(AccountRecord(id="sim", name="Simulador 2", kind="simulator"))
        assert accounts.get("sim").name == "Simulador 2"
        assert [a.id for a in accounts.list()] == ["sim"]
        accounts.set_sync_state(
            SyncStateRecord(account_id="sim", folder="INBOX", last_uid=4, updated_at=NOW)
        )
        assert accounts.get_sync_state("sim", "INBOX").last_uid == 4
        assert accounts.get_sync_state("sim", "Enviados") is None
        assert accounts.delete("sim") is True
        assert accounts.delete("sim") is False

    def test_settings_get_set_all(self, settings) -> None:
        assert settings.get("auto_send") is None
        settings.set("auto_send", {"enabled": True}, updated_by="admin")
        assert settings.get("auto_send") == {"enabled": True}
        settings.set("threshold", 0.9)
        assert settings.all() == {"auto_send": {"enabled": True}, "threshold": 0.9}

    def test_users_create_and_lookup(self, users) -> None:
        assert users.count() == 0
        users.create(
            UserRecord(
                id="u1",
                username="recepcion",
                password_hash="$argon2id$v=19$test",
                role=Role.RECEPCION,
                created_at=NOW,
            )
        )
        assert users.count() == 1
        assert users.by_username("recepcion").id == "u1"
        assert users.by_username("missing") is None
        assert [u.username for u in users.list()] == ["recepcion"]


class TestTracesAutoSendEval:
    def test_trace_lifecycle(self, traces) -> None:
        traces.start(
            TraceRecord(
                id="tr1",
                run_id="run-1",
                message_id="m1",
                started_at=NOW,
                model="fake",
            )
        )
        traces.add_span(
            TraceSpanRecord(
                id="sp1",
                trace_id="tr1",
                seq=0,
                node="ingest",
                started_at=NOW,
                duration_ms=12,
                detail={"detail": "ok"},
            )
        )
        traces.finish(
            "tr1", status="ok", finished_at=NOW + timedelta(seconds=1), outcome="auto_send"
        )
        loaded = traces.get("tr1")
        assert loaded.status == "ok"
        assert loaded.outcome == "auto_send"
        assert traces.by_run_id("run-1").id == "tr1"
        assert [s.node for s in traces.spans("tr1")] == ["ingest"]
        assert [t.id for t in traces.list_traces()] == ["tr1"]

    def test_auto_send_log_counts_window(self, auto_sends) -> None:
        auto_sends.add(
            AutoSendLogRecord(id="l1", ts=NOW, recipient_hash="h1", kind="ack", ticket_id="tk1")
        )
        auto_sends.add(
            AutoSendLogRecord(id="l2", ts=NOW - timedelta(days=2), recipient_hash="h1", kind="ack")
        )
        assert auto_sends.count_since("h1", "ack", NOW - timedelta(hours=24)) == 1
        assert auto_sends.count_since("h1", "auto", NOW - timedelta(hours=24)) == 0

    def test_eval_runs_and_results(self, evals) -> None:
        evals.create_run(EvalRunRecord(id="ev1", started_at=NOW, model="fake", provider="fake"))
        evals.add_result(
            EvalResultRecord(
                run_id="ev1", scenario_id="SC-001", passed=True, detail={"ok": True}, latency_ms=10
            )
        )
        evals.finish_run("ev1", {"scenario_pass_rate": 1.0})
        assert evals.get_run("ev1").summary["scenario_pass_rate"] == 1.0
        assert [r.scenario_id for r in evals.results("ev1")] == ["SC-001"]
        assert [r.id for r in evals.list_runs()] == ["ev1"]
