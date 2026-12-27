"""
storage.py - saves form responses and usage stats to a local SQLite file.

No Google account needed: everything goes to data/app.db on your computer.
Open it with any SQLite viewer, or export to CSV:

    python storage.py --export          # writes data/visitors.csv and data/questions.csv
    python storage.py --summary         # quick counts in the terminal

What is stored (shown to users in the consent notice):
  visitors  - gender, age range, college year, city, when they started
  questions - which term/course/module, which lecture answered, timings
              (NOT the question text, unless STORE_QUESTION_TEXT=1)
"""

import argparse
import csv
import os
import sqlite3
import threading
import uuid
from datetime import datetime

from security import safe_text

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("APP_DB_PATH", os.path.join(PROJECT_DIR, "data", "app.db"))
STORE_QUESTION_TEXT = os.getenv("STORE_QUESTION_TEXT", "0") == "1"

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS visitors (
    visitor_id   TEXT PRIMARY KEY,
    started_at   TEXT NOT NULL,
    gender       TEXT,
    age_range    TEXT,
    college_year TEXT,
    city         TEXT
);
CREATE TABLE IF NOT EXISTS questions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    visitor_id      TEXT,
    asked_at        TEXT NOT NULL,
    term            TEXT,
    course          TEXT,
    module          TEXT,
    lecture_id      TEXT,
    used_cache      INTEGER,
    queue_wait_s    REAL,
    first_words_s   REAL,
    total_s         REAL,
    prompt_tokens   INTEGER,
    status          TEXT,
    question_text   TEXT
);
"""


def _connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.executescript(SCHEMA)
    return conn


def _now():
    return datetime.now().isoformat(timespec="seconds")


def save_visitor(gender, age_range, college_year, city):
    """Count one visitor. Returns the visitor_id for this browser session. The four details came
    from a form that no longer exists; new visitors are stored with them empty."""
    vid = uuid.uuid4().hex[:12]
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO visitors VALUES (?, ?, ?, ?, ?, ?)",
            (vid, _now(), gender, age_range, college_year, safe_text(city).title()),
        )
    return vid


def log_question(visitor_id, term, course, module, lecture_id=None, used_cache=None,
                 queue_wait_s=None, first_words_s=None, total_s=None,
                 prompt_tokens=None, status="ok", question_text=None):
    with _lock, _connect() as conn:
        conn.execute(
            """INSERT INTO questions (visitor_id, asked_at, term, course, module, lecture_id,
               used_cache, queue_wait_s, first_words_s, total_s, prompt_tokens, status, question_text)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (visitor_id, _now(), term, course, module, lecture_id,
             None if used_cache is None else int(used_cache),
             _r(queue_wait_s), _r(first_words_s), _r(total_s), prompt_tokens, status,
             question_text if STORE_QUESTION_TEXT else None),
        )


def _r(x):
    return None if x is None else round(x, 2)


def summary():
    with _lock, _connect() as conn:
        c = conn.cursor()
        visitors = c.execute("SELECT COUNT(*) FROM visitors").fetchone()[0]
        questions = c.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        today = c.execute("SELECT COUNT(*) FROM questions WHERE asked_at >= date('now','localtime')").fetchone()[0]
        avg = c.execute("SELECT AVG(total_s), AVG(queue_wait_s) FROM questions WHERE status='ok'").fetchone()
        top_courses = c.execute(
            "SELECT COALESCE(course,'(all courses)'), COUNT(*) n FROM questions GROUP BY 1 ORDER BY n DESC LIMIT 5"
        ).fetchall()
        cities = c.execute(
            "SELECT city, COUNT(*) n FROM visitors WHERE city != '' GROUP BY city ORDER BY n DESC LIMIT 5"
        ).fetchall()
    return {"visitors": visitors, "questions": questions, "questions_today": today,
            "avg_answer_s": _r(avg[0]), "avg_wait_s": _r(avg[1]),
            "top_courses": top_courses, "top_cities": cities}


def export_csv():
    out_dir = os.path.dirname(DB_PATH)
    paths = []
    with _lock, _connect() as conn:
        for table in ("visitors", "questions"):
            cur = conn.execute(f"SELECT * FROM {table}")
            path = os.path.join(out_dir, f"{table}.csv")
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow([d[0] for d in cur.description])
                w.writerows(cur.fetchall())
            paths.append(path)
    return paths


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    if a.export:
        for p in export_csv():
            print("wrote", p)
    else:
        for k, v in summary().items():
            print(f"{k:16} {v}")
