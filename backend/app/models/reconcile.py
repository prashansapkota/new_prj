from __future__ import annotations
from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field


class MedicationSource(BaseModel):
    system: str = Field(..., min_length=1)
    medication: str = Field(..., min_length=1)
    last_updated: date
    source_reliability: Literal["high", "medium", "low"]
    last_filled: Optional[date] = None


class PatientContext(BaseModel):
    age: int = Field(..., ge=0, le=130)
    conditions: list[str] = Field(default_factory=list)
    recent_labs: Optional[dict[str, float]] = None


class ReconcileRequest(BaseModel):
    patient_context: PatientContext
    sources: list[MedicationSource] = Field(..., min_length=2)


class ReconcileResponse(BaseModel):
    reconciled_medication: str
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    reasoning: str
    recommended_actions: list[str]
    clinical_safety_check: Literal["PASSED", "WARNING", "FAILED"]
    source_used: Optional[str] = None
