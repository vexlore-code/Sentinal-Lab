"""Event Sourcing + CQRS + Transactional Outbox on SQLite WAL (Section 19 & R17 shared store)."""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from src.domain.models import (
    AttributionCandidate,
    AttributionResult,
    AutonomyLevel,
    BlastRadius,
    BurnRateTierResult,
    ClosureRecord,
    EvidenceLink,
    ExclusionImpact,
    GuardEvaluation,
    GuardrailCheckResult,
    GuardrailLayer,
    HistoryEvent,
    IdempotencyClass,
    Incident,
    IncidentStatus,
    IndicatorReport,
    LadderLevel,
    OperatorCorrection,
    RemediationAction,
    RemediationPlan,
    Severity,
    TrajectoryStep,
    VerificationRecord,
)


def _deserialize_incident(raw: dict[str, Any]) -> Incident:
    ind_d = raw.get("indicator")
    indicator = None
    if ind_d:
        ind_copy = dict(ind_d)
        ind_copy["burn_rate_tiers"] = [BurnRateTierResult(**t) for t in ind_copy.get("burn_rate_tiers", [])]
        ind_copy["exclusions_applied"] = [ExclusionImpact(**e) for e in ind_copy.get("exclusions_applied", [])]
        indicator = IndicatorReport(**ind_copy)

    attr_d = raw.get("attribution")
    attribution = None
    if attr_d:
        ac = dict(attr_d)
        ac["candidates"] = [AttributionCandidate(**c) for c in ac.get("candidates", [])]
        ac["evidence_links"] = [EvidenceLink(**e) for e in ac.get("evidence_links", [])]
        attribution = AttributionResult(**ac)

    br_d = raw.get("blast_radius")
    blast_radius = BlastRadius(**br_d) if br_d else None

    plan_d = raw.get("plan")
    plan = None
    if plan_d:
        pc = dict(plan_d)
        acts = []
        for a in pc.get("actions", []):
            ac = dict(a)
            ac["ladder_level"] = LadderLevel(ac["ladder_level"])
            ac["idempotency_class"] = IdempotencyClass(ac["idempotency_class"])
            ac["guard_evaluations"] = [GuardEvaluation(**g) for g in ac.get("guard_evaluations", [])]
            acts.append(RemediationAction(**ac))
        pc["actions"] = acts
        plan = RemediationPlan(**pc)

    ver_d = raw.get("verification")
    verification = VerificationRecord(**ver_d) if ver_d else None

    clo_d = raw.get("closure")
    closure = ClosureRecord(**clo_d) if clo_d else None

    return Incident(
        id=raw["id"],
        scenario_id=raw["scenario_id"],
        title=raw["title"],
        service=raw["service"],
        summary=raw["summary"],
        severity=Severity(raw["severity"]),
        severity_reason=raw["severity_reason"],
        status=IncidentStatus(raw["status"]),
        processing_state=raw["processing_state"],
        decision_state=raw["decision_state"],
        created_at=raw["created_at"],
        updated_at=raw["updated_at"],
        indicator=indicator,
        correlation=raw.get("correlation"),
        attribution=attribution,
        blast_radius=blast_radius,
        plan=plan,
        verification=verification,
        closure=closure,
        error_budget_consumed_pct=float(raw.get("error_budget_consumed_pct", 0.0)),
        error_budget_remaining_pct=float(raw.get("error_budget_remaining_pct", 100.0)),
        autonomy_level=AutonomyLevel(raw.get("autonomy_level", "L1")),
        degraded_mode=bool(raw.get("degraded_mode", False)),
        degraded_reason=raw.get("degraded_reason"),
        operator_question=raw.get("operator_question"),
        human_takeover_by=raw.get("human_takeover_by"),
        pipeline_ended_at=raw.get("pipeline_ended_at"),
        pipeline_end_reason=raw.get("pipeline_end_reason"),
        reading_mode=raw.get("reading_mode", "corrected"),
        evidence_ids=list(raw.get("evidence_ids", [])),
        reopen_count=int(raw.get("reopen_count", 0)),
        recurrence_of=raw.get("recurrence_of"),
    )


class SQLiteEventAuditStore:
    """Durable SQLite WAL store implementing AuditStorePort, Event Sourcing, CQRS projections, and Transactional Outbox."""

    adapter_name = "sqlite_event_store"

    def __init__(self, db_path: Path | str) -> None:
        raw = str(db_path)
        self._is_memory = raw == ":memory:"
        self._lock = threading.RLock()
        self._healthy = True
        self._anchor_conn: Optional[sqlite3.Connection] = None
        if self._is_memory:
            self._uri = f"file:cha_bagan_mem_{uuid.uuid4().hex}?mode=memory&cache=shared"
            self.db_path = Path(":memory:")
            self._anchor_conn = sqlite3.connect(self._uri, uri=True, timeout=15.0, isolation_level=None, check_same_thread=False)
        else:
            self._uri = ""
            self.db_path = Path(db_path)
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _conn(self) -> sqlite3.Connection:
        if self._is_memory:
            conn = sqlite3.connect(self._uri, uri=True, timeout=15.0, isolation_level=None, check_same_thread=False)
        else:
            conn = sqlite3.connect(str(self.db_path), timeout=15.0, isolation_level=None)
            conn.execute("PRAGMA journal_mode=WAL;")
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    id TEXT UNIQUE NOT NULL,
                    entity_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    role TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    timestamp_bst TEXT NOT NULL,
                    note TEXT NOT NULL,
                    before_json TEXT,
                    after_json TEXT,
                    metadata_json TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_events_entity ON events(entity_id);

                CREATE TABLE IF NOT EXISTS incidents_projection (
                    id TEXT PRIMARY KEY,
                    scenario_id TEXT NOT NULL,
                    service TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS idempotency_keys (
                    key TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL,
                    action_id TEXT NOT NULL,
                    outcome_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS trajectories (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id TEXT NOT NULL,
                    step_number INTEGER NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_traj_incident ON trajectories(incident_id);

                CREATE TABLE IF NOT EXISTS corrections (
                    id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS slo_budget_state (
                    service TEXT PRIMARY KEY,
                    consumed_pct REAL NOT NULL,
                    last_incident_id TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS outbox (
                    id TEXT PRIMARY KEY,
                    topic TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    idempotency_key TEXT UNIQUE NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    worker_id TEXT,
                    result_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS worker_heartbeats (
                    worker_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    last_seen TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS scenario_snapshots (
                    incident_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL
                );
                """
            )

    def set_healthy(self, healthy: bool) -> None:
        self._healthy = healthy

    def is_healthy(self) -> bool:
        if not self._healthy:
            return False
        try:
            with self._conn() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except Exception:
            return False

    def append_event(self, event: HistoryEvent, outbox_payload: Optional[dict[str, Any]] = None) -> None:
        with self._lock, self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO events (id, entity_id, event_type, actor, role, timestamp, timestamp_bst, note, before_json, after_json, metadata_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.id,
                        event.entity_id,
                        event.event_type,
                        event.actor,
                        event.role,
                        event.timestamp,
                        event.timestamp_bst,
                        event.note,
                        json.dumps(event.before_state) if event.before_state is not None else None,
                        json.dumps(event.after_state) if event.after_state is not None else None,
                        json.dumps(event.metadata),
                    ),
                )
                if outbox_payload is not None:
                    now_iso = event.timestamp
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO outbox (id, topic, entity_id, idempotency_key, payload_json, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?)
                        """,
                        (
                            f"OUT-{uuid.uuid4().hex[:10].upper()}",
                            outbox_payload.get("topic", event.event_type),
                            event.entity_id,
                            outbox_payload.get("idempotency_key", event.id),
                            json.dumps(outbox_payload),
                            now_iso,
                            now_iso,
                        ),
                    )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def list_events(self, entity_id: Optional[str] = None) -> list[HistoryEvent]:
        with self._lock, self._conn() as conn:
            if entity_id:
                rows = conn.execute("SELECT * FROM events WHERE entity_id = ? ORDER BY seq ASC", (entity_id,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM events ORDER BY seq ASC").fetchall()
        out = []
        for r in rows:
            out.append(
                HistoryEvent(
                    id=r["id"],
                    entity_id=r["entity_id"],
                    event_type=r["event_type"],
                    actor=r["actor"],
                    role=r["role"],
                    timestamp=r["timestamp"],
                    timestamp_bst=r["timestamp_bst"],
                    note=r["note"],
                    before_state=json.loads(r["before_json"]) if r["before_json"] else None,
                    after_state=json.loads(r["after_json"]) if r["after_json"] else None,
                    metadata=json.loads(r["metadata_json"]) if r["metadata_json"] else {},
                )
            )
        return out

    def save_incident(self, incident: Incident) -> None:
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT INTO incidents_projection (id, scenario_id, service, severity, status, updated_at, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    severity=excluded.severity,
                    status=excluded.status,
                    updated_at=excluded.updated_at,
                    payload_json=excluded.payload_json
                """,
                (
                    incident.id,
                    incident.scenario_id,
                    incident.service,
                    incident.severity.value,
                    incident.status.value,
                    incident.updated_at,
                    json.dumps(incident.to_dict()),
                ),
            )

    def get_incident(self, incident_id: str) -> Optional[Incident]:
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT payload_json FROM incidents_projection WHERE id = ?", (incident_id,)).fetchone()
        if not row:
            return None
        return _deserialize_incident(json.loads(row["payload_json"]))

    def list_incidents(
        self,
        severity: Optional[str] = None,
        status: Optional[str] = None,
        service: Optional[str] = None,
    ) -> list[Incident]:
        sql = "SELECT payload_json FROM incidents_projection WHERE 1=1"
        params: list[Any] = []
        if severity:
            sql += " AND severity = ?"
            params.append(severity)
        if status:
            sql += " AND status = ?"
            params.append(status)
        if service:
            sql += " AND service = ?"
            params.append(service)
        sql += " ORDER BY id ASC"
        with self._lock, self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_deserialize_incident(json.loads(r["payload_json"])) for r in rows]

    def get_idempotency_record(self, key: str) -> Optional[dict[str, Any]]:
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT * FROM idempotency_keys WHERE key = ?", (key,)).fetchone()
        if not row:
            return None
        return {
            "key": row["key"],
            "incident_id": row["incident_id"],
            "action_id": row["action_id"],
            "outcome": json.loads(row["outcome_json"]),
            "created_at": row["created_at"],
        }

    def save_idempotency_record(self, key: str, incident_id: str, action_id: str, outcome: dict[str, Any]) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO idempotency_keys (key, incident_id, action_id, outcome_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (key, incident_id, action_id, json.dumps(outcome), now_iso),
            )

    def append_trajectory_step(self, incident_id: str, step: TrajectoryStep) -> None:
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT INTO trajectories (incident_id, step_number, payload_json) VALUES (?, ?, ?)",
                (incident_id, step.step_number, json.dumps(step.to_dict())),
            )

    def get_trajectory(self, incident_id: str) -> list[TrajectoryStep]:
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT payload_json FROM trajectories WHERE incident_id = ? ORDER BY seq ASC", (incident_id,)).fetchall()
        out = []
        for r in rows:
            d = json.loads(r["payload_json"])
            d["guardrail_decisions"] = [
                GuardrailCheckResult(
                    layer=GuardrailLayer(g["layer"]),
                    passed=g["passed"],
                    reason=g["reason"],
                    fault_type=g.get("fault_type"),
                    details=g.get("details", {}),
                )
                for g in d.get("guardrail_decisions", [])
            ]
            out.append(TrajectoryStep(**d))
        return out

    def save_correction(self, correction: OperatorCorrection) -> None:
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO corrections (id, incident_id, created_at, payload_json) VALUES (?, ?, ?, ?)",
                (correction.id, correction.incident_id, correction.created_at, json.dumps(correction.to_dict())),
            )

    def list_corrections(self) -> list[OperatorCorrection]:
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT payload_json FROM corrections ORDER BY created_at ASC").fetchall()
        return [OperatorCorrection(**json.loads(r["payload_json"])) for r in rows]

    def get_budget_state(self, service: str) -> dict[str, Any]:
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT * FROM slo_budget_state WHERE service = ?", (service,)).fetchone()
        if not row:
            return {"service": service, "consumed_pct": 0.0, "remaining_pct": 100.0, "last_incident_id": None}
        c = float(row["consumed_pct"])
        return {
            "service": service,
            "consumed_pct": c,
            "remaining_pct": max(0.0, round(100.0 - c, 4)),
            "last_incident_id": row["last_incident_id"],
            "updated_at": row["updated_at"],
        }

    def update_budget_state(self, service: str, consumed_pct: float, incident_id: str) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT INTO slo_budget_state (service, consumed_pct, last_incident_id, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(service) DO UPDATE SET
                    consumed_pct=excluded.consumed_pct,
                    last_incident_id=excluded.last_incident_id,
                    updated_at=excluded.updated_at
                """,
                (service, min(100.0, float(consumed_pct)), incident_id, now_iso),
            )
        return self.get_budget_state(service)

    def enqueue_outbox(self, topic: str, entity_id: str, payload: dict[str, Any], idempotency_key: str) -> str:
        oid = f"OUT-{uuid.uuid4().hex[:10].upper()}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO outbox (id, topic, entity_id, idempotency_key, payload_json, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?)
                """,
                (oid, topic, entity_id, idempotency_key, json.dumps(payload), now_iso, now_iso),
            )
        return oid

    def claim_pending_outbox(self, worker_id: str, limit: int = 10) -> list[dict[str, Any]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                rows = conn.execute(
                    "SELECT * FROM outbox WHERE status = 'PENDING' ORDER BY created_at ASC LIMIT ?",
                    (limit,),
                ).fetchall()
                claimed = []
                for r in rows:
                    conn.execute(
                        "UPDATE outbox SET status = 'PROCESSING', worker_id = ?, updated_at = ? WHERE id = ?",
                        (worker_id, now_iso, r["id"]),
                    )
                    claimed.append({
                        "id": r["id"],
                        "topic": r["topic"],
                        "entity_id": r["entity_id"],
                        "idempotency_key": r["idempotency_key"],
                        "payload": json.loads(r["payload_json"]),
                        "created_at": r["created_at"],
                    })
                conn.execute("COMMIT")
                return claimed
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def mark_outbox_done(self, outbox_id: str, result: dict[str, Any]) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._conn() as conn:
            conn.execute(
                "UPDATE outbox SET status = 'DONE', result_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(result), now_iso, outbox_id),
            )

    def mark_outbox_failed(self, outbox_id: str, error: str) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._conn() as conn:
            conn.execute(
                "UPDATE outbox SET status = 'PENDING', error = ?, updated_at = ? WHERE id = ?",
                (error, now_iso, outbox_id),
            )

    def outbox_stats(self) -> dict[str, Any]:
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT status, COUNT(*) as c, MIN(created_at) as oldest FROM outbox GROUP BY status").fetchall()
        counts = {r["status"]: r["c"] for r in rows}
        oldest_pending = next((r["oldest"] for r in rows if r["status"] == "PENDING"), None)
        age_sec = 0.0
        if oldest_pending:
            dt = datetime.fromisoformat(oldest_pending.replace("Z", "+00:00"))
            age_sec = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
        return {
            "pending": counts.get("PENDING", 0),
            "processing": counts.get("PROCESSING", 0),
            "done": counts.get("DONE", 0),
            "oldest_pending_age_seconds": round(age_sec, 1),
        }

    def record_worker_heartbeat(self, worker_id: str, status: str = "healthy") -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT INTO worker_heartbeats (worker_id, status, last_seen)
                VALUES (?, ?, ?)
                ON CONFLICT(worker_id) DO UPDATE SET status=excluded.status, last_seen=excluded.last_seen
                """,
                (worker_id, status, now_iso),
            )

    def get_worker_heartbeats(self) -> list[dict[str, Any]]:
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT * FROM worker_heartbeats ORDER BY worker_id ASC").fetchall()
        now = datetime.now(timezone.utc)
        out = []
        for r in rows:
            dt = datetime.fromisoformat(r["last_seen"].replace("Z", "+00:00"))
            age = (now - dt).total_seconds()
            out.append({
                "worker_id": r["worker_id"],
                "status": "stalled" if age > 60 else r["status"],
                "last_seen": r["last_seen"],
                "age_seconds": round(age, 1),
            })
        return out

    def count_actions_last_hour(self, now_iso: str) -> int:
        now = datetime.fromisoformat(now_iso.replace("Z", "+00:00"))
        cutoff = (now - timedelta(hours=1)).isoformat()
        with self._lock, self._conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) as c FROM events WHERE event_type = 'action_executed' AND timestamp >= ?",
                (cutoff,),
            ).fetchone()
        return int(row["c"]) if row else 0

    def save_scenario_snapshot(self, incident_id: str, snapshot: dict[str, Any]) -> None:
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO scenario_snapshots (incident_id, payload_json) VALUES (?, ?)",
                (incident_id, json.dumps(snapshot)),
            )

    def get_scenario_snapshot(self, incident_id: str) -> Optional[dict[str, Any]]:
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT payload_json FROM scenario_snapshots WHERE incident_id = ?", (incident_id,)).fetchone()
        return json.loads(row["payload_json"]) if row else None

    def replay_incident_from_events(self, incident_id: str) -> dict[str, Any]:
        """Event Sourcing replay: reconstructs incident lifecycle state & audit summary purely from the event stream."""
        events = self.list_events(incident_id)
        state: dict[str, Any] = {
            "incident_id": incident_id,
            "event_count": len(events),
            "status": "UNKNOWN",
            "severity": "UNATTRIBUTED",
            "actions_executed": 0,
            "actions_replayed": 0,
            "actions_refused": 0,
            "injections_flagged": 0,
            "verified": False,
            "closed": False,
            "timeline": [],
        }
        status_map = {
            "incident_detected": "DETECTED",
            "cause_attributed": "ATTRIBUTED",
            "cause_declined": "NEEDS_REVIEW",
            "plan_proposed": "PLANNING",
            "approval_requested": "AWAITING_APPROVAL",
            "approval_rejected": "NEEDS_REVIEW",
            "action_executed": "VERIFYING",
            "verification_failed": "PLANNING",
            "incident_resolved": "RESOLVED",
            "incident_escalated": "ESCALATED",
            "incident_reopened": "ATTRIBUTING",
        }
        for ev in events:
            if ev.event_type in status_map:
                state["status"] = status_map[ev.event_type]
            if ev.after_state and "status" in ev.after_state:
                state["status"] = ev.after_state["status"]
            if ev.after_state and "severity" in ev.after_state:
                state["severity"] = ev.after_state["severity"]
            if ev.event_type == "action_executed":
                state["actions_executed"] += 1
            elif ev.event_type == "action_replayed":
                state["actions_replayed"] += 1
            elif ev.event_type == "action_refused":
                state["actions_refused"] += 1
            elif ev.event_type == "prompt_injection_flagged":
                state["injections_flagged"] += 1
            elif ev.event_type == "recovery_verified":
                state["verified"] = True
            elif ev.event_type == "incident_resolved":
                state["closed"] = True
            state["timeline"].append({"event_type": ev.event_type, "actor": ev.actor, "timestamp_bst": ev.timestamp_bst, "note": ev.note})
        return state
