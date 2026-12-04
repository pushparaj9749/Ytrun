"""SQLite local state. Never implicitly reuse ephemeral runner state as durable storage."""
import re
import sqlite3
import unicodedata
from pathlib import Path

STAGES = ('discovery', 'research', 'script', 'voice', 'video', 'thumbnail', 'quality', 'publishing', 'analytics')
TRANSITIONS = {'pending': {'running'}, 'running': {'succeeded', 'failed'},
               'failed': {'running'}, 'succeeded': set()}

SCHEMA = '''
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS topics (
 id INTEGER PRIMARY KEY, title TEXT NOT NULL, normalized_title TEXT NOT NULL UNIQUE,
 source_video_url TEXT, score REAL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS stages (
 topic_id INTEGER NOT NULL REFERENCES topics(id), stage TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('pending','running','failed','succeeded')),
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(topic_id, stage)
);
CREATE TABLE IF NOT EXISTS research_sources (
 id INTEGER PRIMARY KEY, topic_id INTEGER NOT NULL REFERENCES topics(id), url TEXT NOT NULL,
 claim_notes TEXT NOT NULL DEFAULT '', evidence_status TEXT NOT NULL DEFAULT 'unreviewed'
);
CREATE TABLE IF NOT EXISTS artifacts (
 id INTEGER PRIMARY KEY, topic_id INTEGER NOT NULL REFERENCES topics(id),
 kind TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS publications (
 id INTEGER PRIMARY KEY, topic_id INTEGER NOT NULL REFERENCES topics(id), format TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending', youtube_video_id TEXT UNIQUE, scheduled_at TEXT,
 UNIQUE(topic_id, format)
);
CREATE TABLE IF NOT EXISTS analytics (
 id INTEGER PRIMARY KEY, publication_id INTEGER NOT NULL REFERENCES publications(id),
 metric TEXT NOT NULL, value REAL NOT NULL, period_start TEXT, period_end TEXT, collected_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
'''


def connect(path):
    if str(path) != ':memory:':
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute('PRAGMA foreign_keys = ON')
    con.executescript(SCHEMA)
    return con


def normalize_topic(title):
    if not isinstance(title, str): raise ValueError('title must be a string')
    # Unicode-aware; removes punctuation but retains letters, numbers and combining marks.
    text = unicodedata.normalize('NFKC', title).casefold()
    normalized = ' '.join(''.join(c if unicodedata.category(c)[0] in 'LNM' else ' ' for c in text).split())
    if not normalized: raise ValueError('title must contain letters or numbers')
    return normalized


def add_topic(con, title, source_video_url=None, score=None):
    normalized = normalize_topic(title)
    try:
        with con:
            cursor = con.execute('INSERT INTO topics(title, normalized_title, source_video_url, score) VALUES(?,?,?,?)',
                                 (title.strip(), normalized, source_video_url, score))
            tid = cursor.lastrowid
            con.executemany('INSERT INTO stages(topic_id, stage, status) VALUES (?, ?, ?)',
                            [(tid, stage, 'pending') for stage in STAGES])
        return tid
    except sqlite3.IntegrityError as e:
        raise ValueError('Duplicate normalized topic or invalid topic') from e


def set_stage(con, topic_id, stage, status):
    if stage not in STAGES or status not in TRANSITIONS:
        raise ValueError('invalid stage or status')
    with con:
        row = con.execute('SELECT status FROM stages WHERE topic_id=? AND stage=?', (topic_id, stage)).fetchone()
        if row is None: raise ValueError('topic or stage not found')
        if status not in TRANSITIONS[row[0]]: raise ValueError(f'invalid transition {row[0]} -> {status}')
        # Conditional update prevents overwriting a concurrently changed state.
        cur = con.execute('UPDATE stages SET status=?, updated_at=CURRENT_TIMESTAMP WHERE topic_id=? AND stage=? AND status=?',
                          (status, topic_id, stage, row[0]))
        if cur.rowcount != 1: raise ValueError('stage changed concurrently')
