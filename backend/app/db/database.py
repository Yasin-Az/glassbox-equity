"""SQLite schema management and connection factory."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS companies (
    cik TEXT PRIMARY KEY,
    ticker TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    sic TEXT,
    sic_description TEXT,
    sector_category TEXT NOT NULL,
    fiscal_year_end_mmdd TEXT,
    last_synced_at TEXT
);

CREATE TABLE IF NOT EXISTS financial_facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cik TEXT NOT NULL,
    canonical_metric TEXT NOT NULL,
    fiscal_year INTEGER NOT NULL,
    fiscal_period TEXT NOT NULL CHECK (fiscal_period IN ('FY', 'Q1', 'Q2', 'Q3', 'Q4', 'TTM')),
    period_start TEXT,
    period_end TEXT,
    value REAL,
    unit TEXT NOT NULL CHECK (unit IN ('USD', 'shares')),
    raw_xbrl_tag TEXT,
    accession_number TEXT,
    filing_date TEXT,
    form_type TEXT,
    derivation_method TEXT NOT NULL,
    formula_note TEXT,
    FOREIGN KEY (cik) REFERENCES companies(cik) ON DELETE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_financial_facts_unique
    ON financial_facts (cik, canonical_metric, fiscal_year, fiscal_period);

CREATE INDEX IF NOT EXISTS idx_financial_facts_lookup
    ON financial_facts (cik, fiscal_period, fiscal_year DESC);

CREATE TABLE IF NOT EXISTS macro_series (
    series_id TEXT NOT NULL,
    observation_date TEXT NOT NULL,
    value REAL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (series_id, observation_date)
);

CREATE TABLE IF NOT EXISTS market_snapshots (
    ticker TEXT PRIMARY KEY,
    price REAL,
    beta REAL,
    market_cap REAL,
    fetched_at TEXT NOT NULL
);
"""


def init_db(db_path: Path | str) -> Path:
    """Ensure parent directory exists and initialize the SQLite schema."""
    path = Path(db_path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(path), timeout=15.0) as conn:
        conn.execute("PRAGMA busy_timeout=15000;")
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    return path


@contextmanager
def get_connection(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    """Yield a sqlite3 connection with Row factory, busy timeout, and foreign keys enabled."""
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
