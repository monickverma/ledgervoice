"""Local FastAPI demo for LedgerVoice. Run on localhost with synthetic data; do not deploy.

There is no authentication: a valid invoice ID reveals its record, and `/api/invoices` returns every
record. `caller_name` is not escaped: it reaches the page's `innerHTML` through the Triage summary.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from app.hierarchy import HierarchicalAROrchestrator
from app.models import VoiceCallRequest, VoiceCallResponse
from evals.run_benchmarks import run_all_benchmarks

UI_PATH = Path(__file__).resolve().parent.parent / "ui" / "index.html"

app = FastAPI(
    title="LedgerVoice — local accounts receivable prototype",
    version="0.1.0",
)

orchestrator = HierarchicalAROrchestrator()


@app.get("/", response_class=HTMLResponse)
def serve_ui() -> str:
    if not UI_PATH.exists():
        raise HTTPException(status_code=404, detail="UI index.html not found")
    return UI_PATH.read_text(encoding="utf-8")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "invoices_loaded": len(orchestrator.ledger.list_invoices()),
        "policy": orchestrator.policy.model_dump(),
    }


@app.get("/api/invoices")
def list_invoices() -> list[dict]:
    items = []
    for inv in orchestrator.ledger.list_invoices():
        d = inv.model_dump(mode="json")
        d["computed_total"] = inv.computed_total
        d["outstanding_principal"] = inv.outstanding_principal
        items.append(d)
    return items


@app.post("/api/voice/turn", response_model=VoiceCallResponse)
def simulate_voice_turn(req: VoiceCallRequest) -> VoiceCallResponse:
    return orchestrator.process_voice_turn(req)


@app.post("/api/benchmarks")
def execute_benchmarks() -> dict:
    return run_all_benchmarks()
