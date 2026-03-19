from fastapi import APIRouter, Depends

from app.auth import verify_api_key
from app.models.reconcile import ReconcileRequest, ReconcileResponse
from app.services.reconcile_service import reconcile_medications

router = APIRouter(prefix="/api/reconcile", tags=["Reconciliation"])


@router.post("/medication", response_model=ReconcileResponse)
async def reconcile_medication(
    request: ReconcileRequest,
    _: str = Depends(verify_api_key),
) -> ReconcileResponse:
    """
    Reconcile conflicting medication records from multiple healthcare sources.
    Uses AI-powered clinical reasoning to determine the most likely accurate information.
    """
    return reconcile_medications(request)
