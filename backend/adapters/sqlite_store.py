"""SQLite transactional incident/action projections and append-only audit events."""

from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3


class SQLiteStore:
    def __init__(self, path, observer=None):
        self.path = str(path)
        self.observer = observer
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY, scenario TEXT UNIQUE NOT NULL, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS actions (
                    action_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL REFERENCES incidents(incident_id), data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS evidence_records (
                    incident_id TEXT NOT NULL REFERENCES incidents(incident_id), record_id TEXT NOT NULL,
                    kind TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(incident_id,record_id));
                CREATE TABLE IF NOT EXISTS history (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL REFERENCES incidents(incident_id), data TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS history_incident ON history(incident_id, sequence);
                CREATE TABLE IF NOT EXISTS executions (
                    idempotency_key TEXT PRIMARY KEY, incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
                    action_id TEXT NOT NULL REFERENCES actions(action_id), result TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS simulated_cluster (
                    incident_id TEXT NOT NULL REFERENCES incidents(incident_id), target TEXT NOT NULL,
                    field TEXT NOT NULL, value TEXT NOT NULL, mutations INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(incident_id, target, field));
                CREATE TABLE IF NOT EXISTS outbox (
                    job_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
                    action_id TEXT NOT NULL, idempotency_key TEXT UNIQUE NOT NULL,
                    payload TEXT NOT NULL, state TEXT NOT NULL, lease_until REAL NOT NULL DEFAULT 0,
                    attempts INTEGER NOT NULL DEFAULT 0, result TEXT, error TEXT, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS worker_heartbeats (worker_id TEXT PRIMARY KEY, seen_at REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS agent_runs (
                    incident_id TEXT PRIMARY KEY REFERENCES incidents(incident_id), data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS agent_trajectory (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id TEXT NOT NULL REFERENCES incidents(incident_id), data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS corrections (correction_id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS telemetry_deliveries (
                    delivery_key TEXT PRIMARY KEY, signal TEXT NOT NULL, state TEXT NOT NULL,
                    error TEXT, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS git_sagas (
                    saga_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL REFERENCES incidents(incident_id), data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS notification_outbox (
                    event_id INTEGER PRIMARY KEY, payload TEXT NOT NULL,
                    state TEXT NOT NULL DEFAULT 'QUEUED', attempts INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS notifications (
                    event_id INTEGER PRIMARY KEY, payload TEXT NOT NULL);
            """)
            from backend.adapters.event_stream import install

            install(conn)

    def event_stream(self, through=None):
        from backend.adapters.event_stream import read

        with closing(self._connect()) as conn:
            return read(conn, through)

    def config_setting(self, key, default=None):
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT value FROM settings WHERE key=?", (key,)
            ).fetchone()
            return json.loads(row[0]) if row else default

    def rebuild(self, destination, through=None):
        from backend.adapters.event_stream import rebuild

        return rebuild(self, destination, through)

    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def health(self, now, stale_seconds):
        try:
            with closing(self._connect()) as conn:
                conn.execute("SELECT COUNT(*) FROM incidents").fetchone()
                heartbeat = conn.execute(
                    "SELECT MAX(seen_at) FROM worker_heartbeats"
                ).fetchone()[0]
            return {
                "database": True,
                "worker": heartbeat is not None and now - heartbeat <= stale_seconds,
                "worker_last_seen": heartbeat,
            }
        except sqlite3.Error:
            return {"database": False, "worker": False, "worker_last_seen": None}

    @contextmanager
    def transaction(self):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            unit = SQLiteTransaction(conn)
            yield unit
            conn.commit()
            if self.observer:
                for event in unit.pending_events:
                    self.observer.notify(event)
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()


class SQLiteTransaction:
    def __init__(self, connection):
        self.connection = connection
        self.pending_events = []

    def find_scenario(self, scenario):
        row = self.connection.execute(
            "SELECT data FROM incidents WHERE scenario=?", (scenario,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def get(self, incident_id):
        row = self.connection.execute(
            "SELECT data FROM incidents WHERE incident_id=?", (incident_id,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def save(self, incident):
        self.connection.execute(
            "INSERT INTO incidents VALUES(?,?,?) ON CONFLICT(incident_id) DO UPDATE SET data=excluded.data",
            (
                incident["incident_id"],
                incident["scenario"],
                json.dumps(incident, allow_nan=False),
            ),
        )
        actions = list(incident["plan"]["actions"])
        if incident.get("_prior_action"):
            actions.append(incident["_prior_action"])
        for action in actions:
            self.connection.execute(
                "INSERT INTO actions VALUES(?,?,?) ON CONFLICT(action_id) DO UPDATE SET data=excluded.data",
                (
                    action["action_id"],
                    incident["incident_id"],
                    json.dumps(action, allow_nan=False),
                ),
            )

    def append(self, incident_id, event):
        self.connection.execute(
            "INSERT INTO history(incident_id,data) VALUES(?,?)",
            (incident_id, json.dumps(event, allow_nan=False)),
        )
        self.pending_events.append({"incident_id": incident_id, **event})

    def events(self, incident_id):
        return [
            json.loads(row[0])
            for row in self.connection.execute(
                "SELECT data FROM history WHERE incident_id=? ORDER BY sequence",
                (incident_id,),
            )
        ]

    @contextmanager
    def operation(self):
        pending_count = len(self.pending_events)
        self.connection.execute("SAVEPOINT incident_command")
        try:
            yield self
            self.connection.execute("RELEASE SAVEPOINT incident_command")
        except BaseException:
            del self.pending_events[pending_count:]
            self.connection.execute("ROLLBACK TO SAVEPOINT incident_command")
            self.connection.execute("RELEASE SAVEPOINT incident_command")
            raise

    def execution(self, key):
        row = self.connection.execute(
            "SELECT incident_id,action_id,result FROM executions WHERE idempotency_key=?",
            (key,),
        ).fetchone()
        return (
            {"incident_id": row[0], "action_id": row[1], "result": json.loads(row[2])}
            if row
            else None
        )

    def record_execution(self, key, incident_id, action_id, result):
        self.connection.execute(
            "INSERT INTO executions VALUES(?,?,?,?)",
            (key, incident_id, action_id, json.dumps(result)),
        )

    def cluster_value(self, incident_id, target, field):
        row = self.connection.execute(
            "SELECT value FROM simulated_cluster WHERE incident_id=? AND target=? AND field=?",
            (incident_id, target, field),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def set_cluster_value(self, incident_id, target, field, value, mutate=False):
        self.connection.execute(
            """INSERT INTO simulated_cluster VALUES(?,?,?,?,?)
            ON CONFLICT(incident_id,target,field) DO UPDATE SET value=excluded.value, mutations=simulated_cluster.mutations+excluded.mutations""",
            (incident_id, target, field, json.dumps(value), int(mutate)),
        )

    def reset_demo(self):
        # Deliberate demo reset is the sole destructive lifecycle operation.
        # Ordinary incident commands never delete audit records.
        for table in (
            "outbox",
            "git_sagas",
            "agent_trajectory",
            "agent_runs",
            "executions",
            "simulated_cluster",
            "history",
            "actions",
            "evidence_records",
            "incidents",
        ):
            self.connection.execute(f"DELETE FROM {table}")

    def get_agent(self, incident_id):
        row = self.connection.execute(
            "SELECT data FROM agent_runs WHERE incident_id=?", (incident_id,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def save_evidence(self, incident_id, kind, record):
        self.connection.execute(
            "INSERT OR IGNORE INTO evidence_records VALUES(?,?,?,?)",
            (incident_id, record["id"], kind, json.dumps(record, default=str)),
        )

    def evidence_ids(self, incident_id):
        return {
            row[0]
            for row in self.connection.execute(
                "SELECT record_id FROM evidence_records WHERE incident_id=?",
                (incident_id,),
            )
        }

    def evidence(self, incident_id, record_id):
        row = self.connection.execute(
            "SELECT kind,payload FROM evidence_records WHERE incident_id=? AND record_id=?",
            (incident_id, record_id),
        ).fetchone()
        return {"kind": row[0], "record": json.loads(row[1])} if row else None

    def save_agent(self, incident_id, data):
        self.connection.execute(
            "INSERT INTO agent_runs VALUES(?,?) ON CONFLICT(incident_id) DO UPDATE SET data=excluded.data",
            (incident_id, json.dumps(data)),
        )

    def agents(self):
        return [
            (row[0], json.loads(row[1]))
            for row in self.connection.execute(
                "SELECT incident_id,data FROM agent_runs"
            )
        ]

    def append_trajectory(self, incident_id, data):
        self.connection.execute(
            "INSERT INTO agent_trajectory(incident_id,data) VALUES(?,?)",
            (incident_id, json.dumps(data)),
        )

    def trajectory(self, incident_id):
        return [
            json.loads(row[0])
            for row in self.connection.execute(
                "SELECT data FROM agent_trajectory WHERE incident_id=? ORDER BY sequence",
                (incident_id,),
            )
        ]

    def setting(self, key, default=None):
        row = self.connection.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key, value):
        self.connection.execute(
            "INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value)),
        )

    def outbox(self, key):
        row = self.connection.execute(
            "SELECT job_id,incident_id,action_id,state,result,error,attempts FROM outbox WHERE idempotency_key=?",
            (key,),
        ).fetchone()
        if row is None:
            return None
        return {
            "job_id": row[0],
            "incident_id": row[1],
            "action_id": row[2],
            "state": row[3],
            "result": json.loads(row[4]) if row[4] else None,
            "error": row[5],
            "attempts": row[6],
        }

    def enqueue(self, job_id, incident_id, action_id, key, payload, at):
        self.connection.execute(
            "INSERT INTO outbox(job_id,incident_id,action_id,idempotency_key,payload,state,created_at) VALUES(?,?,?,?,?,'QUEUED',?)",
            (job_id, incident_id, action_id, key, json.dumps(payload), at),
        )

    def correction(self, correction_id, data):
        self.connection.execute(
            "INSERT INTO corrections VALUES(?,?)", (correction_id, json.dumps(data))
        )

    def corrections(self):
        return [
            json.loads(row[0])
            for row in self.connection.execute(
                "SELECT data FROM corrections ORDER BY rowid"
            )
        ]

    def action_count_since(self, since, exclude_key=None):
        executed = sum(
            event.get("event_type") == "action_executed"
            and event.get("at", "") >= since
            for row in self.connection.execute("SELECT data FROM history")
            for event in [json.loads(row[0])]
        )
        queued = self.connection.execute(
            "SELECT COUNT(*) FROM outbox WHERE state IN ('QUEUED','CLAIMED') AND created_at>=? AND (? IS NULL OR idempotency_key!=?)",
            (since, exclude_key, exclude_key),
        ).fetchone()[0]
        return executed + queued

    def job(self, job_id):
        row = self.connection.execute(
            "SELECT idempotency_key FROM outbox WHERE job_id=?", (job_id,)
        ).fetchone()
        return self.outbox(row[0]) if row else None

    def git_saga(self, saga_id):
        row = self.connection.execute(
            "SELECT data FROM git_sagas WHERE saga_id=?", (saga_id,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def git_sagas(self, incident_id):
        return [
            json.loads(row[0])
            for row in self.connection.execute(
                "SELECT data FROM git_sagas WHERE incident_id=? ORDER BY rowid",
                (incident_id,),
            )
        ]

    def save_git_saga(self, saga_id, incident_id, data):
        self.connection.execute(
            "INSERT INTO git_sagas VALUES(?,?,?) ON CONFLICT(saga_id) DO UPDATE SET data=excluded.data",
            (saga_id, incident_id, json.dumps(data)),
        )
