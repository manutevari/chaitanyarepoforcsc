import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "tickets.db"
SCHEMA_PATH = PROJECT_ROOT / "db" / "schema.sql"


def ensure_ticket_table():
    conn = sqlite3.connect(DB_PATH)
    with open(SCHEMA_PATH, "r", encoding="utf-8") as file:
        conn.executescript(file.read())
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(tickets)")
    columns = {row[1] for row in cursor.fetchall()}
    if "service_name" not in columns:
        cursor.execute("ALTER TABLE tickets ADD COLUMN service_name TEXT")
    if "severity" not in columns:
        cursor.execute("ALTER TABLE tickets ADD COLUMN severity TEXT DEFAULT 'Low'")
    if "escalation_point" not in columns:
        cursor.execute("ALTER TABLE tickets ADD COLUMN escalation_point TEXT DEFAULT 'CSC Support Team'")
    conn.commit()
    conn.close()

def create_ticket(
    user_name,
    issue_description,
    category,
    kb_reference,
    priority="Normal",
    service_name="Requested Service",
    severity="Low",
    escalation_point="CSC Support Team",
):
    ensure_ticket_table()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO tickets (
            user_name, service_name, issue_description, category,
            severity, escalation_point, kb_reference, priority
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        user_name,
        service_name,
        issue_description,
        category,
        severity,
        escalation_point,
        kb_reference,
        priority,
    ))
    conn.commit()
    ticket_id = cursor.lastrowid
    conn.close()
    return ticket_id

def get_ticket(ticket_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tickets WHERE ticket_id=?", (ticket_id,))
    ticket = cursor.fetchone()
    conn.close()
    return ticket
