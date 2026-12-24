"""Folio ASGI entry point. Run with uvicorn app:app."""

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from folio.answers import answer
from folio.ingest import extract
from folio.retrieval import SearchService, Strategy, tokens
from folio.security import Guard, Settings
from folio.storage import CollectionError, Store

STATIC = Path(__file__).parent / "folio" / "static"


ObjectID = Annotated[int, Field(gt=0, le=2**63 - 1)]


class Query(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    q: str = Field(min_length=1, max_length=500)


class Question(Query):
    mode: Strategy = "Hybrid"
    generate: bool = False


class Label(Query):
    target: int = Field(gt=0, le=2**63 - 1)


def create_app(config: Settings | None = None):
    settings = config or Settings.from_env()
    store = Store(settings.db, demo=not settings.production)
    search = SearchService(store)
    ingest_slot = BoundedSemaphore(1)

    @asynccontextmanager
    async def lifespan(app):
        store.initialize()
        yield

    api = FastAPI(title="Folio", lifespan=lifespan, docs_url=None, redoc_url=None)
    api.add_middleware(Guard, settings=settings)
    if not settings.production:
        api.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=["localhost", "127.0.0.1", "testserver"],
        )
    api.mount("/static", StaticFiles(directory=STATIC), name="static")

    @api.exception_handler(CollectionError)
    async def invalid(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @api.exception_handler(sqlite3.OperationalError)
    async def unavailable(_, exc):
        return JSONResponse({"detail": "Database unavailable."}, status_code=503)

    @api.get("/", include_in_schema=False)
    def home():
        return FileResponse(STATIC / "index.html")

    @api.get("/healthz")
    def health():
        return {"status": "ok"}

    @api.get("/readyz")
    def ready():
        with store.connection() as db:
            db.execute("SELECT docs FROM revisions").fetchone()
        return {"status": "ready"}

    @api.get("/data")
    def data():
        return {**store.metadata(), "generation_enabled": bool(settings.api_key)}

    @api.get("/docs-text/{doc_id}")
    def source(doc_id: ObjectID):
        doc = store.read(doc_id)
        if not doc:
            raise HTTPException(404, "Document not found.")
        return doc

    @api.post("/upload", status_code=201)
    def upload(file: UploadFile):
        if not ingest_slot.acquire(blocking=False):
            raise HTTPException(503, "Another upload is in progress. Try again shortly.")
        try:
            name = file.filename or ""
            body = extract(name, file.file.read(2_000_001))
            return {"id": store.add(name, body)}
        finally:
            ingest_slot.release()

    @api.delete("/remove/{doc_id}", status_code=204)
    def remove(doc_id: ObjectID):
        if not store.remove(doc_id):
            raise HTTPException(404, "Document not found.")

    @api.post("/case", status_code=204)
    def label(item: Label):
        if not tokens(item.q):
            raise CollectionError("Include a searchable word.")
        store.label(item.q, item.target)

    @api.delete("/case/{case_id}", status_code=204)
    def unlabel(case_id: ObjectID):
        if not store.unlabel(case_id):
            raise HTTPException(404, "Question not found.")

    @api.post("/ask")
    def ask(item: Question):
        index, _, _ = search.snapshot()
        hits = index.search(item.q, item.mode)[:3]
        key = settings.api_key if item.generate else ""
        return {"hits": hits, **answer(item.q, hits, key, settings.model)}

    @api.get("/evaluate")
    def evaluate(report: bool = False):
        return evaluation_response(False, report)

    @api.post("/evaluate")
    def refresh(report: bool = False):
        return evaluation_response(True, report)

    def evaluation_response(refresh, report):
        result = search.benchmark(refresh=refresh, report=report)
        if report:
            result["generation_enabled"] = bool(settings.api_key)
        return result

    return api


app = create_app()
