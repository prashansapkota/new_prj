from fastapi import APIRouter, Depends

from app.auth import verify_api_key
from app.models.validate import ValidateRequest, ValidateResponse
from app.services.validate_service import validate_data_quality

router = APIRouter(prefix="/api/validate", tags=["Validation"])


@router.post("/data-quality", response_model=ValidateResponse)
async def validate_record_quality(
    request: ValidateRequest,
    _: str = Depends(verify_api_key),
) -> ValidateResponse:
    """
    Score a patient record across four data quality dimensions:
    completeness, accuracy, timeliness, and clinical plausibility.
    """
    return validate_data_quality(request)
