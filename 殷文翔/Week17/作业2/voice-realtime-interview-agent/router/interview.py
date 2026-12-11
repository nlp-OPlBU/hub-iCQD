"""FastAPI routes for interview preparation and final evaluation."""
from fastapi import APIRouter

from models import (
    EvaluateInterviewRequest,
    EvaluateInterviewResponse,
    GenerateAdviceRequest,
    GenerateAdviceResponse,
    ParseDocumentRequest,
    ParseDocumentResponse,
    PrepareInterviewRequest,
    PrepareInterviewResponse,
)
from service.advice import generate_interview_advice
from service.documents import parse_document
from service.evaluation import evaluate_interview
from service.preparation import prepare_interview


router = APIRouter()


@router.post("/document", response_model=ParseDocumentResponse)
def document(payload: ParseDocumentRequest):
    return parse_document(payload)


@router.post("/prepare", response_model=PrepareInterviewResponse)
def prepare(payload: PrepareInterviewRequest):
    return prepare_interview(payload)


@router.post("/extract", response_model=EvaluateInterviewResponse)
def extract_answers(payload: EvaluateInterviewRequest):
    return evaluate_interview(payload)


@router.post("/advice", response_model=GenerateAdviceResponse)
def advice(payload: GenerateAdviceRequest):
    return generate_interview_advice(payload)
