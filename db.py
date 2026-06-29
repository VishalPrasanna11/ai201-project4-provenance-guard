import json
import sqlite3
from datetime import datetime, timezone

from config import DATABASE_PATH


def get_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS content (
            content_id TEXT PRIMARY KEY,
            creator_id TEXT NOT NULL,
            text TEXT,
            content_type TEXT DEFAULT 'text',
            metadata_json TEXT,
            attribution TEXT,
            confidence REAL,
            status TEXT DEFAULT 'classified',
            llm_score REAL,
            stylometric_score REAL,
            burstiness_score REAL,
            metadata_score REAL,
            label TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            content_id TEXT,
            creator_id TEXT,
            timestamp TEXT NOT NULL,
            data_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS verified_creators (
            creator_id TEXT PRIMARY KEY,
            verified_at TEXT NOT NULL,
            sample_confidence REAL
        );
        """
    )
    conn.commit()
    conn.close()


def save_content(record: dict):
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO content (
            content_id, creator_id, text, content_type, metadata_json,
            attribution, confidence, status, llm_score, stylometric_score,
            burstiness_score, metadata_score, label, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            record["content_id"],
            record["creator_id"],
            record.get("text"),
            record.get("content_type", "text"),
            json.dumps(record.get("metadata")) if record.get("metadata") else None,
            record["attribution"],
            record["confidence"],
            record.get("status", "classified"),
            record.get("llm_score"),
            record.get("stylometric_score"),
            record.get("burstiness_score"),
            record.get("metadata_score"),
            record["label"],
            record["created_at"],
        ),
    )
    conn.commit()
    conn.close()


def get_content(content_id: str):
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM content WHERE content_id = ?", (content_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def update_content_status(content_id: str, status: str):
    conn = get_connection()
    conn.execute(
        "UPDATE content SET status = ? WHERE content_id = ?", (status, content_id)
    )
    conn.commit()
    conn.close()


def append_audit_log(event_type: str, content_id: str, creator_id: str, data: dict):
    entry = {
        "event_type": event_type,
        "content_id": content_id,
        "creator_id": creator_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **data,
    }
    conn = get_connection()
    conn.execute(
        "INSERT INTO audit_log (event_type, content_id, creator_id, timestamp, data_json) VALUES (?, ?, ?, ?, ?)",
        (
            event_type,
            content_id,
            creator_id,
            entry["timestamp"],
            json.dumps(entry),
        ),
    )
    conn.commit()
    conn.close()
    return entry


def get_audit_log(limit: int = 50):
    conn = get_connection()
    rows = conn.execute(
        "SELECT data_json FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [json.loads(row["data_json"]) for row in rows]


def is_verified_creator(creator_id: str) -> bool:
    conn = get_connection()
    row = conn.execute(
        "SELECT 1 FROM verified_creators WHERE creator_id = ?", (creator_id,)
    ).fetchone()
    conn.close()
    return row is not None


def verify_creator(creator_id: str, sample_confidence: float):
    conn = get_connection()
    conn.execute(
        """
        INSERT OR REPLACE INTO verified_creators (creator_id, verified_at, sample_confidence)
        VALUES (?, ?, ?)
        """,
        (creator_id, datetime.now(timezone.utc).isoformat(), sample_confidence),
    )
    conn.commit()
    conn.close()


def get_verification_status(creator_id: str):
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM verified_creators WHERE creator_id = ?", (creator_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_dashboard_stats():
    conn = get_connection()
    attribution_rows = conn.execute(
        """
        SELECT attribution, COUNT(*) as count
        FROM content
        WHERE attribution IS NOT NULL
        GROUP BY attribution
        """
    ).fetchall()

    total_submissions = conn.execute("SELECT COUNT(*) FROM content").fetchone()[0]
    total_appeals = conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE event_type = 'appeal'"
    ).fetchone()[0]

    signal_rows = conn.execute(
        """
        SELECT llm_score, stylometric_score, burstiness_score, metadata_score
        FROM content
        WHERE llm_score IS NOT NULL
        """
    ).fetchall()

    verified_count = conn.execute("SELECT COUNT(*) FROM verified_creators").fetchone()[0]
    conn.close()

    attribution_counts = {row["attribution"]: row["count"] for row in attribution_rows}

    disagreement_count = 0
    scored_count = 0
    for row in signal_rows:
        scores = [s for s in [row["llm_score"], row["stylometric_score"], row["burstiness_score"], row["metadata_score"]] if s is not None]
        if len(scores) >= 2:
            scored_count += 1
            if max(scores) - min(scores) > 0.4:
                disagreement_count += 1

    appeal_rate = (total_appeals / total_submissions * 100) if total_submissions > 0 else 0
    disagreement_rate = (disagreement_count / scored_count * 100) if scored_count > 0 else 0

    return {
        "attribution_counts": attribution_counts,
        "total_submissions": total_submissions,
        "total_appeals": total_appeals,
        "appeal_rate": round(appeal_rate, 1),
        "disagreement_rate": round(disagreement_rate, 1),
        "verified_creators": verified_count,
    }
