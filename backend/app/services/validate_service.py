"""
Data quality validation service — rule-based scoring + AI enhancement.
"""
from __future__ import annotations
import re
from datetime import date, datetime

from app.models.validate import ValidateRequest, ValidateResponse, QualityIssue, ScoreBreakdown
from app.utils.clinical_rules import is_bp_plausible, is_heart_rate_plausible, is_temperature_plausible, is_spo2_plausible
from app.services.openai_service import get_validation_from_ai


def validate_data_quality(request: ValidateRequest) -> ValidateResponse:
    issues: list[QualityIssue] = []

    # ── 1. Completeness ───────────────────────────────────────────────────────
    completeness_score = 100
    if not request.demographics:
        issues.append(QualityIssue(field="demographics", issue="Demographics block is missing", severity="high"))
        completeness_score -= 25
    else:
        demo = request.demographics
        if not demo.name:
            issues.append(QualityIssue(field="demographics.name", issue="Patient name not documented", severity="medium"))
            completeness_score -= 10
        if not demo.dob:
            issues.append(QualityIssue(field="demographics.dob", issue="Date of birth not documented", severity="medium"))
            completeness_score -= 10
        if not demo.gender:
            issues.append(QualityIssue(field="demographics.gender", issue="Gender not documented", severity="low"))
            completeness_score -= 5

    if not request.allergies:
        issues.append(QualityIssue(field="allergies", issue="No allergies documented — likely incomplete rather than NKDA", severity="medium"))
        completeness_score -= 15

    if not request.medications:
        issues.append(QualityIssue(field="medications", issue="No medications documented", severity="medium"))
        completeness_score -= 10

    if not request.conditions:
        issues.append(QualityIssue(field="conditions", issue="No conditions/diagnoses documented", severity="medium"))
        completeness_score -= 10

    if not request.vital_signs:
        issues.append(QualityIssue(field="vital_signs", issue="No vital signs documented", severity="medium"))
        completeness_score -= 15

    completeness_score = max(0, completeness_score)

    # ── 2. Accuracy (vital signs physiological plausibility) ─────────────────
    accuracy_score = 100
    if request.vital_signs:
        vs = request.vital_signs
        if vs.blood_pressure:
            if not is_bp_plausible(vs.blood_pressure):
                issues.append(QualityIssue(
                    field="vital_signs.blood_pressure",
                    issue=f"Blood pressure '{vs.blood_pressure}' is physiologically implausible",
                    severity="high",
                ))
                accuracy_score -= 35

        if vs.heart_rate is not None:
            if not is_heart_rate_plausible(vs.heart_rate):
                issues.append(QualityIssue(
                    field="vital_signs.heart_rate",
                    issue=f"Heart rate {vs.heart_rate} bpm is outside plausible range (20–300)",
                    severity="high",
                ))
                accuracy_score -= 25

        if vs.temperature is not None:
            if not is_temperature_plausible(vs.temperature):
                issues.append(QualityIssue(
                    field="vital_signs.temperature",
                    issue=f"Temperature {vs.temperature} is outside plausible range",
                    severity="medium",
                ))
                accuracy_score -= 20

        if vs.oxygen_saturation is not None:
            if not is_spo2_plausible(vs.oxygen_saturation):
                issues.append(QualityIssue(
                    field="vital_signs.oxygen_saturation",
                    issue=f"SpO2 {vs.oxygen_saturation}% is outside plausible range (50–100)",
                    severity="high",
                ))
                accuracy_score -= 25

    accuracy_score = max(0, accuracy_score)

    # ── 3. Timeliness ────────────────────────────────────────────────────────
    timeliness_score = 100
    if request.last_updated:
        try:
            last_updated_dt = datetime.strptime(request.last_updated, "%Y-%m-%d").date()
            days_old = (date.today() - last_updated_dt).days
            if days_old > 365:
                issues.append(QualityIssue(field="last_updated", issue=f"Data is {days_old // 30}+ months old — may be significantly outdated", severity="high"))
                timeliness_score = max(0, 100 - min(days_old // 3, 90))
            elif days_old > 210:
                issues.append(QualityIssue(field="last_updated", issue=f"Data is {days_old // 30}+ months old", severity="medium"))
                timeliness_score = max(30, 100 - days_old // 4)
            elif days_old > 90:
                timeliness_score = max(60, 100 - days_old // 6)
        except ValueError:
            issues.append(QualityIssue(field="last_updated", issue=f"Date format '{request.last_updated}' could not be parsed (expected YYYY-MM-DD)", severity="low"))
            timeliness_score = 50
    else:
        issues.append(QualityIssue(field="last_updated", issue="No last_updated timestamp provided", severity="medium"))
        timeliness_score = 40

    # ── 4. Clinical Plausibility (AI-enhanced) ───────────────────────────────
    clinical_plausibility_score = 100
    ai_data = get_validation_from_ai(request.model_dump(mode="json"))

    if ai_data:
        clinical_plausibility_score = ai_data.get("clinical_plausibility_score", 80)
        for ai_issue in ai_data.get("ai_issues", []):
            # Avoid duplicating rule-based issues
            field = ai_issue.get("field", "unknown")
            if not any(i.field == field for i in issues):
                issues.append(QualityIssue(
                    field=field,
                    issue=ai_issue.get("issue", "AI-detected issue"),
                    severity=ai_issue.get("severity", "medium"),
                ))

    # ── Weighted overall score ────────────────────────────────────────────────
    overall = int(
        completeness_score * 0.25
        + accuracy_score * 0.25
        + timeliness_score * 0.25
        + clinical_plausibility_score * 0.25
    )

    return ValidateResponse(
        overall_score=overall,
        breakdown=ScoreBreakdown(
            completeness=completeness_score,
            accuracy=accuracy_score,
            timeliness=timeliness_score,
            clinical_plausibility=clinical_plausibility_score,
        ),
        issues_detected=issues,
    )
