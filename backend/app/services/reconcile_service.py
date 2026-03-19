"""
Reconciliation service — rule-based pre-processing + OpenAI reasoning.
"""
from __future__ import annotations
from app.models.reconcile import ReconcileRequest, ReconcileResponse
from app.services.openai_service import get_reconciliation_from_ai


def reconcile_medications(request: ReconcileRequest) -> ReconcileResponse:
    """
    Main reconciliation pipeline:
    1. Sort sources by recency
    2. Weight by reliability
    3. Call OpenAI for clinical reasoning
    """
    # Sort sources: most recent first
    sorted_sources = sorted(
        request.sources,
        key=lambda s: s.last_updated,
        reverse=True,
    )

    # Delegate to AI service (with caching + fallback)
    return get_reconciliation_from_ai(request.patient_context, sorted_sources)
