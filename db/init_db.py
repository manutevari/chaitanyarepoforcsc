import sqlite3
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def init_db():
    conn = sqlite3.connect(PROJECT_ROOT / "tickets.db")
    with open(PROJECT_ROOT / "db" / "schema.sql", "r", encoding="utf-8") as file:
        conn.executescript(file.read())
    conn.commit()
    conn.close()
    print("Database initialized with tickets table.")


if __name__ == "__main__":
    init_db()
