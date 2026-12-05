"""Atomic row events for projections, including raw SQL worker updates.

SQLite triggers capture every committed projection mutation in the same
transaction/savepoint. Migration imports existing records once. Rebuild writes
only a NEW database; it cannot replace a running user's store.
"""

import json
from contextlib import closing
from pathlib import Path

from backend.core.events import replay

TABLES = (
    "incidents",
    "evidence_records",
    "actions",
    "history",
    "executions",
    "simulated_cluster",
    "outbox",
    "agent_runs",
    "agent_trajectory",
    "settings",
    "corrections",
    "telemetry_deliveries",
    "git_sagas",
    "notification_outbox",
    "notifications",
)


def schema(connection):
    return {
        table: connection.execute(f'PRAGMA table_info("{table}")').fetchall()
        for table in TABLES
    }


def install(connection):
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS event_stream (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            table_name TEXT NOT NULL, operation TEXT NOT NULL,
            payload TEXT NOT NULL, recorded_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS event_meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
        INSERT OR IGNORE INTO event_meta VALUES('recording',1);
    """)
    connection.execute("BEGIN IMMEDIATE")
    try:
        connection.execute("DROP TRIGGER IF EXISTS queue_notification")
        connection.execute(
            """CREATE TRIGGER queue_notification AFTER INSERT ON history
            WHEN (SELECT value FROM event_meta WHERE key='recording')=1
            BEGIN INSERT OR IGNORE INTO notification_outbox(event_id,payload)
            VALUES(NEW.sequence,json_object('incident_id',NEW.incident_id,'event',json(NEW.data))); END"""
        )
        schemas = schema(connection)
        if not connection.execute(
            "SELECT 1 FROM event_meta WHERE key='bootstrapped'"
        ).fetchone():
            for table, columns in schemas.items():
                names = [column[1] for column in columns]
                for row in connection.execute(f'SELECT * FROM "{table}"').fetchall():
                    connection.execute(
                        "INSERT INTO event_stream(table_name,operation,payload,recorded_at) VALUES(?,'UPSERT',?,strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                        (table, json.dumps(dict(zip(names, row)))),
                    )
            connection.execute("INSERT INTO event_meta VALUES('bootstrapped',1)")
        for table, columns in schemas.items():
            for operation, prefix, kind in [
                ("INSERT", "NEW", "UPSERT"),
                ("UPDATE", "NEW", "UPSERT"),
                ("DELETE", "OLD", "DELETE"),
            ]:
                fields = ",".join(
                    f"'{column[1]}',{prefix}.\"{column[1]}\"" for column in columns
                )
                changed = (
                    " AND NOT ("
                    + " AND ".join(
                        f'OLD."{column[1]}" IS NEW."{column[1]}"' for column in columns
                    )
                    + ")"
                    if operation == "UPDATE"
                    else ""
                )
                connection.execute(
                    f'DROP TRIGGER IF EXISTS "event_{table}_{operation}"'
                )
                connection.execute(
                    f"""CREATE TRIGGER "event_{table}_{operation}" AFTER {operation} ON "{table}"
                    WHEN (SELECT value FROM event_meta WHERE key='recording')=1{changed}
                    BEGIN INSERT INTO event_stream(table_name,operation,payload,recorded_at)
                    VALUES('{table}','{kind}',json_object({fields}),strftime('%Y-%m-%dT%H:%M:%fZ','now')); END"""
                )
        connection.execute(
            """INSERT OR IGNORE INTO notification_outbox(event_id,payload)
            SELECT sequence,json_object('incident_id',incident_id,'event',json(data)) FROM history
            WHERE NOT EXISTS(SELECT 1 FROM notifications WHERE event_id=history.sequence)"""
        )
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def read(connection, through=None):
    return [
        {
            "sequence": row[0],
            "table": row[1],
            "operation": row[2],
            "row": json.loads(row[3]),
            "at": row[4],
        }
        for row in connection.execute(
            "SELECT * FROM event_stream WHERE (? IS NULL OR sequence<=?) ORDER BY sequence",
            (through, through),
        )
    ]


def rebuild(store, destination, through=None):
    from backend.adapters.sqlite_store import SQLiteStore

    destination = Path(destination)
    # O_EXCL semantics prevent overwriting another store, even with concurrent requests.
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb"):
        pass
    restored = SQLiteStore(destination)
    with closing(store._connect()) as source:
        events = read(source, through)
        schemas = schema(source)
    keys = {
        table: [
            column[1] for column in sorted(columns, key=lambda c: c[5]) if column[5]
        ]
        for table, columns in schemas.items()
    }
    projections = replay(events, keys)
    with closing(restored._connect()) as target:
        target.execute("BEGIN IMMEDIATE")
        try:
            target.execute("UPDATE event_meta SET value=0 WHERE key='recording'")
            for table, rows in projections.items():
                for row in rows.values():
                    names = ",".join(f'"{name}"' for name in row)
                    placeholders = ",".join("?" for _ in row)
                    target.execute(
                        f'INSERT INTO "{table}" ({names}) VALUES ({placeholders})',
                        tuple(row.values()),
                    )
            for event in events:
                target.execute(
                    "INSERT INTO event_stream VALUES(?,?,?,?,?)",
                    (
                        event["sequence"],
                        event["table"],
                        event["operation"],
                        json.dumps(event["row"]),
                        event["at"],
                    ),
                )
            target.execute("UPDATE event_meta SET value=1 WHERE key='recording'")
            target.commit()
        except BaseException:
            target.rollback()
            raise
    return {
        "database": str(destination),
        "events": len(events),
        "through": events[-1]["sequence"] if events else 0,
        "rows": {table: len(rows) for table, rows in projections.items()},
    }
