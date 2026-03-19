"""
Unit tests for clinical rules utilities.
"""
from datetime import date
from app.utils.clinical_rules import (
    is_bp_plausible,
    is_heart_rate_plausible,
    is_temperature_plausible,
    get_reliability_weight,
    parse_blood_pressure,
)
from app.services.reconcile_service import reconcile_medications
from app.models.reconcile import ReconcileRequest, PatientContext, MedicationSource


# ── Test 1: Most recent source is ranked first ────────────────────────────────
def test_sort_sources_by_date(monkeypatch):
    """Most recent source should be given priority when passed to AI."""
    calls = []

    def mock_ai(patient_context, sorted_sources):
        calls.append([s.last_updated for s in sorted_sources])
        from app.models.reconcile import ReconcileResponse
        return ReconcileResponse(
            reconciled_medication="Metformin 500mg",
            confidence_score=0.9,
            reasoning="Test",
            recommended_actions=[],
            clinical_safety_check="PASSED",
        )

    monkeypatch.setattr(
        "app.services.reconcile_service.get_reconciliation_from_ai", mock_ai
    )

    request = ReconcileRequest(
        patient_context=PatientContext(age=60, conditions=["Diabetes"]),
        sources=[
            MedicationSource(
                system="Old Hospital",
                medication="Metformin 1000mg",
                last_updated=date(2023, 1, 1),
                source_reliability="high",
            ),
            MedicationSource(
                system="New Clinic",
                medication="Metformin 500mg",
                last_updated=date(2025, 1, 20),
                source_reliability="high",
            ),
        ],
    )

    reconcile_medications(request)
    # First source in the sorted list should be the newer one
    assert calls[0][0] == date(2025, 1, 20)


# ── Test 2: Reliability weights are correct ───────────────────────────────────
def test_reliability_weighting():
    assert get_reliability_weight("high") == 1.0
    assert get_reliability_weight("medium") == 0.7
    assert get_reliability_weight("low") == 0.4
    assert get_reliability_weight("unknown") == 0.4  # default


# ── Test 3: Blood pressure implausibility detection ──────────────────────────
def test_bp_implausibility():
    assert not is_bp_plausible("340/180")   # systolic too high
    assert not is_bp_plausible("0/0")       # zeros
    assert not is_bp_plausible("120/130")   # diastolic > systolic
    assert is_bp_plausible("120/80")        # normal
    assert is_bp_plausible("90/60")         # low but plausible
    assert is_bp_plausible("180/110")       # hypertensive but plausible


# ── Test 4: Stale data timeliness scoring ────────────────────────────────────
def test_stale_data_timeliness():
    from app.models.validate import ValidateRequest
    from app.services.validate_service import validate_data_quality
    from unittest.mock import patch

    with patch("app.services.validate_service.get_validation_from_ai", return_value=None):
        req = ValidateRequest(last_updated="2020-01-01")  # very old
        result = validate_data_quality(req)
        assert result.breakdown.timeliness < 50
        assert any("old" in i.issue.lower() for i in result.issues_detected)


# ── Test 5: Empty allergies flagged ──────────────────────────────────────────
def test_empty_allergies_flagged():
    from app.models.validate import ValidateRequest
    from app.services.validate_service import validate_data_quality
    from unittest.mock import patch

    with patch("app.services.validate_service.get_validation_from_ai", return_value=None):
        req = ValidateRequest(allergies=[])
        result = validate_data_quality(req)
        allergy_issues = [i for i in result.issues_detected if "allerg" in i.field.lower()]
        assert len(allergy_issues) > 0


# ── Test 6: Heart rate out of range ──────────────────────────────────────────
def test_heart_rate_plausibility():
    assert not is_heart_rate_plausible(5)    # impossibly low
    assert not is_heart_rate_plausible(400)  # impossibly high
    assert is_heart_rate_plausible(72)       # normal
    assert is_heart_rate_plausible(200)      # high but possible (SVT etc)


# ── Test 7: Blood pressure parsing ───────────────────────────────────────────
def test_bp_parsing():
    assert parse_blood_pressure("120/80") == (120, 80)
    assert parse_blood_pressure("120 / 80") == (120, 80)
    assert parse_blood_pressure("invalid") is None
