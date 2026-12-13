"""FastAPI service.

Run: uvicorn greenradar.api:app --reload
"""

from __future__ import annotations

import hashlib
from functools import lru_cache

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from . import __version__
from .analyzer import analyze_document
from .llm import get_provider
from .llm.extractor import answer_question
from .models import AnalysisResult, Document
from .pdf import load_pdf

MAX_BYTES = 60 * 1024 * 1024

app = FastAPI(
    title="Greenwashing Radar API",
    version=__version__,
    description="Extract GHG/energy/water KPIs and climate targets from TR/EN sustainability reports and flag greenwashing risks.",
)

_DOCS: dict[str, Document] = {}  # in-memory cache keyed by sha256, enough for a demo


class AskResponse(BaseModel):
    answer: str | None
    sources: list[dict]
    mode: str


@lru_cache(maxsize=1)
def _provider():
    return get_provider()


async def _load(file: UploadFile) -> tuple[str, Document]:
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "PDF too large (max 60 MB)")
    if not data.startswith(b"%PDF"):
        raise HTTPException(415, "file is not a PDF")
    key = hashlib.sha256(data).hexdigest()
    if key not in _DOCS:
        try:
            _DOCS[key] = load_pdf(data, name=file.filename or "report.pdf")
        except Exception as e:  # corrupt PDFs
            raise HTTPException(422, f"could not parse PDF: {e}") from e
    return key, _DOCS[key]


@app.get("/health")
def health() -> dict:
    p = _provider()
    return {"status": "ok", "version": __version__, "llm": p.name if p else "none"}


@app.post("/analyze", response_model=AnalysisResult)
async def analyze(file: UploadFile = File(...), use_llm: bool = Form(True)) -> AnalysisResult:
    _, doc = await _load(file)
    return analyze_document(doc, llm=_provider() if use_llm else None)


@app.post("/ask", response_model=AskResponse)
async def ask(file: UploadFile = File(...), question: str = Form(...)) -> AskResponse:
    _, doc = await _load(file)
    return AskResponse(**answer_question(doc, question, llm=_provider()))
