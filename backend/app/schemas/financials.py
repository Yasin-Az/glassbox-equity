"""Pydantic v2 schemas for Phase 1 company profile, audited financial statements, and macro snapshots."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.normalization.sector_guardrails import SectorCategory


class Provenance(BaseModel):
    """Full SEC EDGAR data lineage for any normalized accounting line item."""

    raw_xbrl_tag: str | None = None
    accession_number: str | None = None
    filing_date: str | None = None
    form_type: str | None = None
    period_start: str | None = None
    period_end: str | None = None
    fiscal_year: int
    fiscal_period: Literal["FY", "Q1", "Q2", "Q3", "Q4", "TTM"]
    derivation_method: str
    formula_note: str | None = None
    sec_archive_url: str | None = None
    missing_reason: str | None = None


class AuditedValue(BaseModel):
    """Normalized financial fact paired with immutable audit provenance."""

    canonical_metric: str
    value: float | None = None
    unit: Literal["USD", "shares"]
    provenance: Provenance


class ModelEligibilitySchema(BaseModel):
    enabled: bool
    reason: str | None = None


class CompanyProfile(BaseModel):
    cik: str
    ticker: str
    name: str
    sic: str | None = None
    sic_description: str | None = None
    sector_category: SectorCategory
    fiscal_year_end_mmdd: str | None = None
    last_synced_at: str | None = None
    country: str = "US"
    accounting_standard: str = "US-GAAP"
    reporting_currency: str = "USD"
    adr_ratio: float = 1.0
    price: float | None = None
    market_cap: float | None = None
    beta: float | None = None
    model_eligibility: dict[str, ModelEligibilitySchema]


class CachedCompanySummary(BaseModel):
    cik: str
    ticker: str
    name: str
    sic: str | None = None
    sector_category: SectorCategory
    country: str = "US"
    accounting_standard: str = "US-GAAP"
    reporting_currency: str = "USD"
    adr_ratio: float = 1.0
    last_synced_at: str | None = None
    fy_count: int = 0
    latest_fy: int | None = None


class FinancialPeriodPayload(BaseModel):
    fiscal_year: int
    fiscal_period: Literal["FY", "Q1", "Q2", "Q3", "Q4", "TTM"]
    period_end: str | None = None
    income_statement: dict[str, AuditedValue] = Field(default_factory=dict)
    balance_sheet: dict[str, AuditedValue] = Field(default_factory=dict)
    cash_flow: dict[str, AuditedValue] = Field(default_factory=dict)


class FinancialsResponse(BaseModel):
    ticker: str
    cik: str
    period_mode: Literal["annual", "quarterly", "ttm"]
    periods: list[FinancialPeriodPayload]


class SyncResponse(BaseModel):
    ticker: str
    cik: str
    name: str
    sector_category: SectorCategory
    facts_stored: int
    fy_years: list[int]
    last_synced_at: str


class MacroObservation(BaseModel):
    series_id: str
    observation_date: str
    value: float | None = None
    unit: str
    description: str
    source: str | None = None
    fetched_at: str | None = None


class MacroSnapshotResponse(BaseModel):
    dgs10: MacroObservation | None = None
    fedfunds: MacroObservation | None = None
    cpiaucsl: MacroObservation | None = None
    cpi_yoy: MacroObservation | None = None
    fetched_at: str | None = None
