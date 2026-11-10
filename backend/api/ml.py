from fastapi import APIRouter

from backend.app.schemas import MLAnalyzeRequest, MLAnalyzeResponse
from backend.ml_models.service import analyze, generate_summary

router = APIRouter(prefix="/ml", tags=["ML-сервис"])


@router.post("/analyze", response_model=MLAnalyzeResponse)
def analyze_content(payload: MLAnalyzeRequest):
    data = analyze(payload.title, payload.content or "", raw_date=payload.raw_date)
    return MLAnalyzeResponse(**data)


@router.post("/summary")
def summarize_content(payload: MLAnalyzeRequest):
    return generate_summary(payload.title, payload.content or "")