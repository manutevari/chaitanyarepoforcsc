CREATE TABLE IF NOT EXISTS tickets (
    ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_name TEXT,
    service_name TEXT,
    issue_description TEXT,
    category TEXT,
    severity TEXT DEFAULT 'Low',
    escalation_point TEXT DEFAULT 'CSC Support Team',
    kb_reference TEXT,
    priority TEXT DEFAULT 'Normal',
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    status TEXT DEFAULT 'Open'
);
