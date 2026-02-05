import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "workflow.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS workflows (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS steps (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        workflow_id INTEGER NOT NULL,
        step_order INTEGER NOT NULL,
        model TEXT NOT NULL,
        prompt TEXT NOT NULL,
        criteria_type TEXT NOT NULL,     -- contains | regex | json_valid
        criteria_value TEXT NOT NULL,    -- value or empty string
        max_retries INTEGER NOT NULL DEFAULT 2,
        context_mode TEXT NOT NULL DEFAULT 'full',  -- full (for now)
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY(workflow_id) REFERENCES workflows(id) ON DELETE CASCADE,
        UNIQUE(workflow_id, step_order)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        workflow_id INTEGER NOT NULL,
        status TEXT NOT NULL,            -- running | success | failed
        current_step_order INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        finished_at TEXT,
        FOREIGN KEY(workflow_id) REFERENCES workflows(id) ON DELETE CASCADE
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id INTEGER NOT NULL,
        step_id INTEGER NOT NULL,
        attempt_no INTEGER NOT NULL,
        prompt_sent TEXT NOT NULL,
        output_text TEXT NOT NULL,
        passed INTEGER NOT NULL CHECK(passed IN (0, 1)),
        fail_reason TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
        FOREIGN KEY(step_id) REFERENCES steps(id) ON DELETE CASCADE
    );
    """)

    conn.commit()
    conn.close()


def seed_sample():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) AS c FROM workflows;")
    if cur.fetchone()["c"] == 0:
        cur.execute("INSERT INTO workflows (name) VALUES (?);", ("Sample: Calculator Builder",))
        workflow_id = cur.lastrowid

        steps = [
            (workflow_id, 1, "kimi-k2-instruct-0905", "Write a Python function for a calculator.", "contains", "def", 2, "full"),
            (workflow_id, 2, "kimi-k2-instruct-0905", "Create a requirements list if needed.", "contains", "requirements", 2, "full"),
        ]

        for row in steps:
            cur.execute("""
                INSERT INTO steps
                (workflow_id, step_order, model, prompt, criteria_type, criteria_value, max_retries, context_mode)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """, row)

    conn.commit()
    conn.close()


def create_workflow(name):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("INSERT INTO workflows (name) VALUES (?);", (name,))
    conn.commit()
    wf_id = cur.lastrowid
    conn.close()
    return wf_id

def list_workflows():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id, name, created_at FROM workflows ORDER BY id DESC;")
    rows = cur.fetchall()
    conn.close()
    return rows

def get_workflow(workflow_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id, name, created_at FROM workflows WHERE id = ?;", (workflow_id,))
    wf = cur.fetchone()
    conn.close()
    return wf

def list_steps(workflow_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, step_order, model, prompt, criteria_type, criteria_value, max_retries, context_mode, created_at
        FROM steps
        WHERE workflow_id = ?
        ORDER BY step_order ASC;
    """, (workflow_id,))
    rows = cur.fetchall()
    conn.close()
    return rows

def add_step(workflow_id, model, prompt, criteria_type, criteria_value, max_retries, context_mode):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT COALESCE(MAX(step_order), 0) AS m FROM steps WHERE workflow_id = ?;", (workflow_id,))
    next_order = cur.fetchone()["m"] + 1

    cur.execute("""
        INSERT INTO steps (workflow_id, step_order, model, prompt, criteria_type, criteria_value, max_retries, context_mode)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?);
    """, (workflow_id, next_order, model, prompt, criteria_type, criteria_value, max_retries, context_mode))

    conn.commit()
    step_id = cur.lastrowid
    conn.close()
    return step_id, next_order

def create_run(workflow_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO runs (workflow_id, status, current_step_order)
        VALUES (?, 'running', 1);
    """, (workflow_id,))
    conn.commit()
    run_id = cur.lastrowid
    conn.close()
    return run_id

def update_run(run_id, status=None, current_step_order=None, finished=False):
    conn = get_conn()
    cur = conn.cursor()

    fields = []
    values = []

    if status is not None:
        fields.append("status = ?")
        values.append(status)

    if current_step_order is not None:
        fields.append("current_step_order = ?")
        values.append(current_step_order)

    if finished:
        fields.append("finished_at = datetime('now')")

    if len(fields) == 0:
        conn.close()
        return

    sql = "UPDATE runs SET " + ", ".join(fields) + " WHERE id = ?;"
    values.append(run_id)

    cur.execute(sql, tuple(values))
    conn.commit()
    conn.close()

def get_run(run_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, workflow_id, status, current_step_order, created_at, finished_at
        FROM runs
        WHERE id = ?;
    """, (run_id,))
    row = cur.fetchone()
    conn.close()
    return row

def list_attempts_for_run(run_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT a.id, a.step_id, a.attempt_no, a.prompt_sent, a.output_text,
               a.passed, a.fail_reason, a.created_at,
               a.model_used, a.prompt_tokens, a.completion_tokens, a.total_tokens, a.cost_usd,
               s.step_order
        FROM attempts a
        JOIN steps s ON s.id = a.step_id
        WHERE a.run_id = ?
        ORDER BY s.step_order ASC, a.attempt_no ASC, a.id ASC;
    """, (run_id,))
    rows = cur.fetchall()
    conn.close()
    return rows


def list_runs_for_workflow(workflow_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, status, current_step_order, created_at, finished_at
        FROM runs
        WHERE workflow_id = ?
        ORDER BY id DESC
        LIMIT 50;
    """, (workflow_id,))
    rows = cur.fetchall()
    conn.close()
    return rows

def update_workflow(workflow_id, name):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("UPDATE workflows SET name = ? WHERE id = ?;", (name, workflow_id))
    conn.commit()
    changed = cur.rowcount
    conn.close()
    return changed

def delete_workflow(workflow_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM workflows WHERE id = ?;", (workflow_id,))
    conn.commit()
    changed = cur.rowcount
    conn.close()
    return changed

def update_step(step_id, model, prompt, criteria_type, criteria_value, max_retries, context_mode):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        UPDATE steps
        SET model = ?, prompt = ?, criteria_type = ?, criteria_value = ?, max_retries = ?, context_mode = ?
        WHERE id = ?;
    """, (model, prompt, criteria_type, criteria_value, max_retries, context_mode, step_id))
    conn.commit()
    changed = cur.rowcount
    conn.close()
    return changed

def delete_step(step_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM steps WHERE id = ?;", (step_id,))
    conn.commit()
    changed = cur.rowcount
    conn.close()
    return changed

def ensure_column(table_name, column_def_sql):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_def_sql};")
        conn.commit()
    except Exception:
        pass
    conn.close()

def insert_attempt(run_id, step_id, attempt_no, prompt_sent, output_text, passed, fail_reason,
                   model_used="", prompt_tokens=0, completion_tokens=0, total_tokens=0, cost_usd=0.0):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO attempts
        (run_id, step_id, attempt_no, prompt_sent, output_text, passed, fail_reason,
         model_used, prompt_tokens, completion_tokens, total_tokens, cost_usd)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, (run_id, step_id, attempt_no, prompt_sent, output_text, 1 if passed else 0, fail_reason,
          model_used, prompt_tokens, completion_tokens, total_tokens, cost_usd))
    conn.commit()
    conn.close()

