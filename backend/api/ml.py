from fastapi import APIRouter

from backend.app.schemas import MLAnalyzeRequest, MLAnalyzeResponse
from backend.ml_models.service import analyze, generate_summary, ml_circuit_breaker

router = APIRouter(prefix="/ml", tags=["ML-сервис"])


@router.get("/status")
def get_ml_status():
    """Возвращает текущее состояние ML-сервиса и Circuit Breaker."""
    return ml_circuit_breaker.get_status()


@router.post("/analyze", response_model=MLAnalyzeResponse)
def analyze_content(payload: MLAnalyzeRequest):
    data = analyze(payload.title, payload.content or "", raw_date=payload.raw_date)
    return MLAnalyzeResponse(**data)


@router.post("/summary")
def summarize_content(payload: MLAnalyzeRequest):
    return generate_summary(payload.title, payload.content or "")