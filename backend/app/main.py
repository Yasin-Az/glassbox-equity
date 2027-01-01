"""GlassBox Equity FastAPI application entrypoint (Phase 1)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.config import settings
from app.db.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db(settings.resolved_db_path)
    yield


app = FastAPI(
    title="GlassBox Equity API",
    description=(
        "Auditable SEC EDGAR fundamental analysis workbench — Phase 1: "
        "Data Engine, XBRL Normalization & Provenance Store."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "phase": "1"}
