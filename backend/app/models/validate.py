from __future__ import annotations
from typing import Literal, Optional
from pydantic import BaseModel, Field


class Demographics(BaseModel):
    name: Optional[str] = None
    dob: Optional[str] = None
    gender: Optional[str] = None


class VitalSigns(BaseModel):
    blood_pressure: Optional[str] = None
    heart_rate: Optional[float] = None
    temperature: Optional[float] = None
    oxygen_saturation: Optional[float] = None


class ValidateRequest(BaseModel):
    demographics: Optional[Demographics] = None
    medications: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    vital_signs: Optional[VitalSigns] = None
    last_updated: Optional[str] = None


class QualityIssue(BaseModel):
    field: str
    issue: str
    severity: Literal["high", "medium", "low"]


class ScoreBreakdown(BaseModel):
    completeness: int = Field(..., ge=0, le=100)
    accuracy: int = Field(..., ge=0, le=100)
    timeliness: int = Field(..., ge=0, le=100)
    clinical_plausibility: int = Field(..., ge=0, le=100)


class ValidateResponse(BaseModel):
    overall_score: int = Field(..., ge=0, le=100)
    breakdown: ScoreBreakdown
    issues_detected: list[QualityIssue]
