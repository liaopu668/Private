"""Append-only SQLite store for match records and timestamped bookmaker snapshots."""
import hashlib
import json
import sqlite3
from datetime import datetime


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS matches (
    match_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    league TEXT NOT NULL,
    season TEXT NOT NULL,
    match_date TEXT NOT NULL,
    kickoff_utc TEXT,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    home_goals INTEGER,
    away_goals INTEGER,
    status TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS odds_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    match_id TEXT NOT NULL REFERENCES matches(match_id),
    source_id TEXT NOT NULL,
    bookmaker TEXT NOT NULL,
    market TEXT NOT NULL,
    phase TEXT NOT NULL,
    captured_at_utc TEXT NOT NULL,
    license_cleared INTEGER NOT NULL CHECK (license_cleared IN (0,1)),
    UNIQUE(match_id, source_id, bookmaker, market, phase, captured_at_utc)
);
CREATE TABLE IF NOT EXISTS odds_selections (
    snapshot_id TEXT NOT NULL REFERENCES odds_snapshots(snapshot_id) ON DELETE CASCADE,
    selection TEXT NOT NULL,
    decimal_odds REAL NOT NULL CHECK (decimal_odds > 1.0),
    PRIMARY KEY(snapshot_id, selection)
);
CREATE INDEX IF NOT EXISTS idx_odds_match_market_time
ON odds_snapshots(match_id, market, captured_at_utc);
"""


def _iso_utc(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    from datetime import timezone
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _snapshot_id(match_id, source_id, bookmaker, market, phase, captured):
    raw = "|".join((match_id, source_id, bookmaker, market, phase, captured))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def initialize_store(path):
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA)


def import_matches(path, rows):
    inserted = 0
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        for row in rows:
            payload = json.dumps(row, ensure_ascii=False, sort_keys=True)
            conn.execute("""
                INSERT INTO matches(match_id,source_id,league,season,match_date,kickoff_utc,
                    home_team,away_team,home_goals,away_goals,status,payload_json)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(match_id) DO NOTHING
            """, (row["match_id"], row.get("source_id", "unknown"), row["league_code"],
                  row["season"], row["match_date"], row.get("kickoff_utc") or None,
                  row["home_team"], row["away_team"],
                  row.get("home_goals") if row.get("home_goals") != "" else None,
                  row.get("away_goals") if row.get("away_goals") != "" else None,
                  row.get("status", "scheduled"), payload))
            inserted += conn.execute("SELECT changes()").fetchone()[0]
    return inserted


def import_odds_rows(path, rows, source_id, license_cleared=False):
    if not license_cleared:
        raise PermissionError("odds source licence must be explicitly cleared before ingestion")
    inserted_snapshots = 0
    inserted_selections = 0
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        for row in rows:
            captured = _iso_utc(row["captured_at_utc"])
            odds = float(row["decimal_odds"])
            if odds <= 1.0:
                raise ValueError("decimal odds must be greater than 1.0")
            match = conn.execute(
                "SELECT kickoff_utc FROM matches WHERE match_id=?", (row["match_id"],)
            ).fetchone()
            if match is None:
                raise ValueError(f"unknown match_id: {row['match_id']}")
            if match[0] and datetime.fromisoformat(captured.replace("Z","+00:00")) >= datetime.fromisoformat(match[0].replace("Z","+00:00")):
                raise ValueError("odds capture must be strictly before kickoff")
            sid = _snapshot_id(row["match_id"], source_id, row["bookmaker"],
                               row["market"], row["phase"], captured)
            conn.execute("""
                INSERT INTO odds_snapshots(snapshot_id,match_id,source_id,bookmaker,market,
                    phase,captured_at_utc,license_cleared)
                VALUES(?,?,?,?,?,?,?,1) ON CONFLICT(snapshot_id) DO NOTHING
            """, (sid,row["match_id"],source_id,row["bookmaker"],row["market"],
                  row["phase"],captured))
            inserted_snapshots += conn.execute("SELECT changes()").fetchone()[0]
            conn.execute("""INSERT INTO odds_selections(snapshot_id,selection,decimal_odds)
                VALUES(?,?,?) ON CONFLICT(snapshot_id,selection) DO NOTHING""",
                (sid,row["selection"],odds))
            inserted_selections += conn.execute("SELECT changes()").fetchone()[0]
    return {"snapshots_inserted": inserted_snapshots, "selections_inserted": inserted_selections}


def store_counts(path):
    with sqlite3.connect(path) as conn:
        return {
            "matches": conn.execute("SELECT COUNT(*) FROM matches").fetchone()[0],
            "odds_snapshots": conn.execute("SELECT COUNT(*) FROM odds_snapshots").fetchone()[0],
            "odds_selections": conn.execute("SELECT COUNT(*) FROM odds_selections").fetchone()[0],
        }
