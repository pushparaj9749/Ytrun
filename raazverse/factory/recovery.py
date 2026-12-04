"""Record stage attempts without claiming SQLite is remotely durable."""
import json
from datetime import datetime, timezone
from .db import STAGES


def init_attempts(con):
    con.execute('''CREATE TABLE IF NOT EXISTS stage_attempts (
        id INTEGER PRIMARY KEY, topic_id INTEGER NOT NULL REFERENCES topics(id),
        stage TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
        status TEXT NOT NULL, retry_count INTEGER NOT NULL, error TEXT, output_refs TEXT)''')
    con.commit()


def utcnow(): return datetime.now(timezone.utc).isoformat()


def run_stage(con, topic_id, stage, operation, max_attempts=3):
    """Runs once per call. Completed stage returns prior outputs; failure can retry.

    operation must be idempotent; this helper cannot reconcile external side effects.
    Do not use this helper for publishing or network mutations.
    """
    if stage not in STAGES or stage == 'publishing': raise ValueError('unsupported stage')
    init_attempts(con)
    previous = con.execute('SELECT status, output_refs FROM stage_attempts WHERE topic_id=? AND stage=? ORDER BY id DESC LIMIT 1', (topic_id, stage)).fetchone()
    if previous and previous[0] == 'succeeded': return json.loads(previous[1])
    if previous and previous[0] == 'running': raise RuntimeError('stage has an incomplete attempt; reconcile manually')
    count = con.execute('SELECT COUNT(*) FROM stage_attempts WHERE topic_id=? AND stage=?', (topic_id, stage)).fetchone()[0]
    if count >= max_attempts: raise RuntimeError('retry limit reached')
    with con:
        cur = con.execute('INSERT INTO stage_attempts(topic_id, stage, started_at, status, retry_count) VALUES(?,?,?,?,?)',
                          (topic_id, stage, utcnow(), 'running', count))
        attempt = cur.lastrowid
    try:
        result = operation()
        encoded = json.dumps(result, ensure_ascii=False)
    except Exception as exc:
        # Record exception type only: exceptions can contain credentials or provider responses.
        with con: con.execute('UPDATE stage_attempts SET status=?, finished_at=?, error=? WHERE id=?', ('failed', utcnow(), type(exc).__name__, attempt))
        raise
    with con:
        con.execute('UPDATE stage_attempts SET status=?, finished_at=?, output_refs=? WHERE id=?', ('succeeded', utcnow(), encoded, attempt))
    return result
