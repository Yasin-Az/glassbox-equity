"""Repository methods for querying and upserting normalized SEC and FRED data."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Iterable

from app.db.database import get_connection, init_db

_INITIALIZED_DBS: set[str] = set()
_INIT_LOCK = threading.Lock()


class FinancialRepository:
    """Clean sqlite3 repository without heavy ORM overhead."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        key = str(self.db_path.resolve()) if str(self.db_path) != ":memory:" else ":memory:"
        if key == ":memory:":
            init_db(self.db_path)
        elif key not in _INITIALIZED_DBS or not self.db_path.exists():
            with _INIT_LOCK:
                if key not in _INITIALIZED_DBS or not self.db_path.exists():
                    init_db(self.db_path)
                    _INITIALIZED_DBS.add(key)

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------
    def upsert_company(self, company: dict[str, Any]) -> None:
        payload = {
            **company,
            "country": company.get("country") or "US",
            "accounting_standard": company.get("accounting_standard") or "US-GAAP",
            "reporting_currency": company.get("reporting_currency") or "USD",
            "adr_ratio": float(company.get("adr_ratio") if company.get("adr_ratio") is not None else 1.0),
        }
        sql = """
        INSERT INTO companies (
            cik, ticker, name, sic, sic_description,
            sector_category, fiscal_year_end_mmdd, last_synced_at,
            country, accounting_standard, reporting_currency, adr_ratio
        ) VALUES (
            :cik, :ticker, :name, :sic, :sic_description,
            :sector_category, :fiscal_year_end_mmdd, :last_synced_at,
            :country, :accounting_standard, :reporting_currency, :adr_ratio
        )
        ON CONFLICT(cik) DO UPDATE SET
            ticker = excluded.ticker,
            name = excluded.name,
            sic = excluded.sic,
            sic_description = excluded.sic_description,
            sector_category = excluded.sector_category,
            fiscal_year_end_mmdd = excluded.fiscal_year_end_mmdd,
            last_synced_at = excluded.last_synced_at,
            country = excluded.country,
            accounting_standard = excluded.accounting_standard,
            reporting_currency = excluded.reporting_currency,
            adr_ratio = excluded.adr_ratio
        """
        with get_connection(self.db_path) as conn:
            conn.execute(sql, payload)

    def get_company_by_ticker(self, ticker: str) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM companies WHERE UPPER(ticker) = UPPER(?)",
                (ticker.strip(),),
            ).fetchone()
            return dict(row) if row else None

    def get_company_by_cik(self, cik: str) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM companies WHERE cik = ?",
                (str(cik).zfill(10),),
            ).fetchone()
            return dict(row) if row else None

    def list_companies(self) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM companies ORDER BY ticker ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Financial Facts
    # ------------------------------------------------------------------
    def upsert_financial_facts(self, facts: Iterable[dict[str, Any]]) -> int:
        sql = """
        INSERT INTO financial_facts (
            cik, canonical_metric, fiscal_year, fiscal_period,
            period_start, period_end, value, unit,
            raw_xbrl_tag, accession_number, filing_date, form_type,
            derivation_method, formula_note
        ) VALUES (
            :cik, :canonical_metric, :fiscal_year, :fiscal_period,
            :period_start, :period_end, :value, :unit,
            :raw_xbrl_tag, :accession_number, :filing_date, :form_type,
            :derivation_method, :formula_note
        )
        ON CONFLICT(cik, canonical_metric, fiscal_year, fiscal_period) DO UPDATE SET
            period_start = excluded.period_start,
            period_end = excluded.period_end,
            value = excluded.value,
            unit = excluded.unit,
            raw_xbrl_tag = excluded.raw_xbrl_tag,
            accession_number = excluded.accession_number,
            filing_date = excluded.filing_date,
            form_type = excluded.form_type,
            derivation_method = excluded.derivation_method,
            formula_note = excluded.formula_note
        """
        rows = list(facts)
        if not rows:
            return 0
        with get_connection(self.db_path) as conn:
            conn.executemany(sql, rows)
        return len(rows)

    def replace_financial_facts_for_company(
        self, cik: str, facts: Iterable[dict[str, Any]]
    ) -> int:
        """Atomically replace all facts for a CIK during a full resync."""
        rows = list(facts)
        sql = """
        INSERT INTO financial_facts (
            cik, canonical_metric, fiscal_year, fiscal_period,
            period_start, period_end, value, unit,
            raw_xbrl_tag, accession_number, filing_date, form_type,
            derivation_method, formula_note
        ) VALUES (
            :cik, :canonical_metric, :fiscal_year, :fiscal_period,
            :period_start, :period_end, :value, :unit,
            :raw_xbrl_tag, :accession_number, :filing_date, :form_type,
            :derivation_method, :formula_note
        )
        ON CONFLICT(cik, canonical_metric, fiscal_year, fiscal_period) DO UPDATE SET
            period_start = excluded.period_start,
            period_end = excluded.period_end,
            value = excluded.value,
            unit = excluded.unit,
            raw_xbrl_tag = excluded.raw_xbrl_tag,
            accession_number = excluded.accession_number,
            filing_date = excluded.filing_date,
            form_type = excluded.form_type,
            derivation_method = excluded.derivation_method,
            formula_note = excluded.formula_note
        """
        with get_connection(self.db_path) as conn:
            conn.execute("DELETE FROM financial_facts WHERE cik = ?", (cik,))
            if rows:
                conn.executemany(sql, rows)
        return len(rows)

    def get_financial_facts(
        self,
        cik: str,
        fiscal_periods: list[str] | None = None,
        fiscal_years: list[int] | None = None,
        canonical_metrics: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["cik = ?"]
        params: list[Any] = [cik]
        if fiscal_periods:
            placeholders = ",".join("?" for _ in fiscal_periods)
            clauses.append(f"fiscal_period IN ({placeholders})")
            params.extend(fiscal_periods)
        if fiscal_years:
            placeholders = ",".join("?" for _ in fiscal_years)
            clauses.append(f"fiscal_year IN ({placeholders})")
            params.extend(fiscal_years)
        if canonical_metrics:
            placeholders = ",".join("?" for _ in canonical_metrics)
            clauses.append(f"canonical_metric IN ({placeholders})")
            params.extend(canonical_metrics)

        sql = (
            f"SELECT * FROM financial_facts WHERE {' AND '.join(clauses)} "
            "ORDER BY fiscal_year DESC, fiscal_period ASC, canonical_metric ASC"
        )
        with get_connection(self.db_path) as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_available_fiscal_years(
        self, cik: str, fiscal_period: str = "FY", limit: int | None = None
    ) -> list[int]:
        sql = (
            "SELECT DISTINCT fiscal_year FROM financial_facts "
            "WHERE cik = ? AND fiscal_period = ? ORDER BY fiscal_year DESC"
        )
        params: list[Any] = [cik, fiscal_period]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        with get_connection(self.db_path) as conn:
            rows = conn.execute(sql, params).fetchall()
            return [int(r["fiscal_year"]) for r in rows]

    def get_available_quarters(
        self, cik: str, limit_years: int | None = None
    ) -> list[tuple[int, str]]:
        sql = (
            "SELECT DISTINCT fiscal_year, fiscal_period FROM financial_facts "
            "WHERE cik = ? AND fiscal_period IN ('Q1', 'Q2', 'Q3', 'Q4') "
            "ORDER BY fiscal_year DESC, fiscal_period DESC"
        )
        with get_connection(self.db_path) as conn:
            rows = conn.execute(sql, (cik,)).fetchall()
        pairs = [(int(r["fiscal_year"]), str(r["fiscal_period"])) for r in rows]
        if limit_years is not None and pairs:
            distinct_years = sorted({y for y, _ in pairs}, reverse=True)[:limit_years]
            allowed = set(distinct_years)
            pairs = [p for p in pairs if p[0] in allowed]
        return pairs

    # ------------------------------------------------------------------
    # Macro Series
    # ------------------------------------------------------------------
    def upsert_macro_series(self, observations: Iterable[dict[str, Any]]) -> int:
        sql = """
        INSERT INTO macro_series (series_id, observation_date, value, fetched_at)
        VALUES (:series_id, :observation_date, :value, :fetched_at)
        ON CONFLICT(series_id, observation_date) DO UPDATE SET
            value = excluded.value,
            fetched_at = excluded.fetched_at
        """
        rows = list(observations)
        if not rows:
            return 0
        with get_connection(self.db_path) as conn:
            conn.executemany(sql, rows)
        return len(rows)

    def get_latest_macro_observation(self, series_id: str) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM macro_series
                WHERE series_id = ? AND value IS NOT NULL
                ORDER BY observation_date DESC
                LIMIT 1
                """,
                (series_id,),
            ).fetchone()
            return dict(row) if row else None

    def get_macro_series(
        self, series_id: str, limit: int | None = None
    ) -> list[dict[str, Any]]:
        sql = (
            "SELECT * FROM macro_series WHERE series_id = ? "
            "ORDER BY observation_date DESC"
        )
        params: list[Any] = [series_id]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        with get_connection(self.db_path) as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Market Snapshots (table ready for Phase 2 market_client.py)
    # ------------------------------------------------------------------
    def upsert_market_snapshot(self, snapshot: dict[str, Any]) -> None:
        sql = """
        INSERT INTO market_snapshots (ticker, price, beta, market_cap, fetched_at)
        VALUES (:ticker, :price, :beta, :market_cap, :fetched_at)
        ON CONFLICT(ticker) DO UPDATE SET
            price = excluded.price,
            beta = excluded.beta,
            market_cap = excluded.market_cap,
            fetched_at = excluded.fetched_at
        """
        with get_connection(self.db_path) as conn:
            conn.execute(sql, snapshot)

    def get_market_snapshot(self, ticker: str) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM market_snapshots WHERE UPPER(ticker) = UPPER(?)",
                (ticker.strip(),),
            ).fetchone()
            return dict(row) if row else None
