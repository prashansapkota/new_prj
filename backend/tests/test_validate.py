"""
Integration tests for FastAPI endpoints using TestClient.
"""
from fastapi.testclient import TestClient
from unittest.mock import patch
from app.main import app
from app.auth import verify_api_key

# Override auth for all tests that need it
async def override_auth():
    return "test-key"

app.dependency_overrides[verify_api_key] = override_auth
client = TestClient(app)


# ── Test 8: Auth rejects missing key ─────────────────────────────────────────
def test_auth_rejects_missing_key():
    # Temporarily remove override to test real auth
    app.dependency_overrides.clear()
    try:
        response = client.post("/api/reconcile/medication", json={})
        assert response.status_code == 401
    finally:
        app.dependency_overrides[verify_api_key] = override_auth


# ── Test 9: Validate endpoint returns expected structure ──────────────────────
def test_validate_returns_structure():
    with patch("app.services.validate_service.get_validation_from_ai", return_value=None):
        response = client.post(
            "/api/validate/data-quality",
            json={
                "demographics": {"name": "Jane Doe", "dob": "1960-05-10", "gender": "F"},
                "medications": ["Aspirin 81mg"],
                "allergies": [],
                "conditions": ["Hypertension"],
                "vital_signs": {"blood_pressure": "120/80", "heart_rate": 72},
                "last_updated": "2025-01-01",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "overall_score" in data
        assert "breakdown" in data
        assert "issues_detected" in data
        assert 0 <= data["overall_score"] <= 100
