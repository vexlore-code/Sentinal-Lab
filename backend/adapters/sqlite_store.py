"""SQLite transactional incident/action projections and append-only audit events."""

from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3


class SQLiteStore:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY, scenario TEXT UNIQUE NOT NULL, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS actions (
                    action_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL REFERENCES incidents(incident_id), data TEXT NOT NULL);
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
            """)

    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def transaction(self):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield SQLiteTransaction(conn)
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()


class SQLiteTransaction:
    def __init__(self, connection):
        self.connection = connection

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
        self.connection.execute("SAVEPOINT incident_command")
        try:
            yield self
            self.connection.execute("RELEASE SAVEPOINT incident_command")
        except BaseException:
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
            "executions",
            "simulated_cluster",
            "history",
            "actions",
            "incidents",
        ):
            self.connection.execute(f"DELETE FROM {table}")
