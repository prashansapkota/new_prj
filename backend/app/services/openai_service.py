"""
OpenAI service with in-memory caching, retry logic, and fallback.
"""
from __future__ import annotations
import hashlib
import json
import time
import logging

from openai import OpenAI, RateLimitError, APIError
from app.config import get_settings
from app.models.reconcile import (
    MedicationSource,
    PatientContext,
    ReconcileResponse,
)
from app.utils.clinical_rules import get_reliability_weight

logger = logging.getLogger(__name__)

# ── In-memory cache ───────────────────────────────────────────────────────────
_reconcile_cache: dict[str, tuple[ReconcileResponse, float]] = {}
_validate_cache: dict[str, tuple[dict, float]] = {}
CACHE_TTL_SECONDS = 3600  # 1 hour


def _get_client() -> OpenAI:
    return OpenAI(api_key=get_settings().openai_api_key)


def _cache_key(data: dict) -> str:
    serialized = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode()).hexdigest()


def _is_cache_valid(timestamp: float) -> bool:
    return (time.time() - timestamp) < CACHE_TTL_SECONDS


# ── Medication Reconciliation ────────────────────────────────────────────────
def get_reconciliation_from_ai(
    patient_context: PatientContext,
    sorted_sources: list[MedicationSource],
) -> ReconcileResponse:
    cache_data = {
        "patient_context": patient_context.model_dump(mode="json"),
        "sources": [s.model_dump(mode="json") for s in sorted_sources],
    }
    key = _cache_key(cache_data)

    # Check cache
    if key in _reconcile_cache:
        cached_result, ts = _reconcile_cache[key]
        if _is_cache_valid(ts):
            logger.info("Reconciliation cache hit")
            return cached_result

    # Build ranked source list for prompt
    ranked = []
    for i, src in enumerate(sorted_sources):
        weight = get_reliability_weight(src.source_reliability)
        ranked.append(
            f"{i+1}. [{src.system}] {src.medication} "
            f"(updated: {src.last_updated}, reliability: {src.source_reliability}, weight: {weight})"
            + (f", last filled: {src.last_filled}" if src.last_filled else "")
        )

    labs_str = ""
    if patient_context.recent_labs:
        labs_str = ", ".join(
            f"{k}: {v}" for k, v in patient_context.recent_labs.items()
        )

    system_prompt = """You are a clinical pharmacist AI assistant helping reconcile conflicting
medication records from different healthcare systems. Your role is to determine the most likely
accurate current medication based on the evidence provided.

Always prioritize patient safety. Consider:
- Recency of records (more recent = more relevant)
- Source reliability weights (high=1.0, medium=0.7, low=0.4)
- Patient's clinical context (age, conditions, lab values)
- Clinical appropriateness of each medication option

Respond with ONLY valid JSON matching this exact schema:
{
  "reconciled_medication": "string",
  "confidence_score": 0.0-1.0,
  "reasoning": "string",
  "recommended_actions": ["string"],
  "clinical_safety_check": "PASSED" | "WARNING" | "FAILED",
  "source_used": "string"
}"""

    user_prompt = f"""Patient Context:
- Age: {patient_context.age}
- Conditions: {', '.join(patient_context.conditions) if patient_context.conditions else 'None documented'}
- Recent Lab Values: {labs_str if labs_str else 'None provided'}

Medication Sources (ranked by recency, most recent first):
{chr(10).join(ranked)}

Please reconcile these conflicting records and identify the most likely accurate current medication."""

    result = _call_openai_with_retry(system_prompt, user_prompt)

    if result:
        try:
            data = json.loads(result)
            response = ReconcileResponse(**data)
            _reconcile_cache[key] = (response, time.time())
            return response
        except Exception as e:
            logger.error(f"Failed to parse AI response: {e}")

    # Fallback: use most recent high-reliability source
    return _fallback_reconciliation(sorted_sources)


def _fallback_reconciliation(sources: list[MedicationSource]) -> ReconcileResponse:
    """Rule-based fallback when AI is unavailable."""
    best = sorted(
        sources,
        key=lambda s: (s.last_updated, get_reliability_weight(s.source_reliability)),
        reverse=True,
    )[0]
    return ReconcileResponse(
        reconciled_medication=best.medication,
        confidence_score=0.50,
        reasoning=(
            "AI service unavailable. Defaulting to most recent high-reliability source. "
            "Manual clinical review is strongly recommended."
        ),
        recommended_actions=[
            "Manually review all sources",
            "Confirm medication with prescribing physician",
        ],
        clinical_safety_check="WARNING",
        source_used=best.system,
    )


# ── Data Quality Validation ──────────────────────────────────────────────────
def get_validation_from_ai(record: dict) -> dict | None:
    key = _cache_key(record)

    if key in _validate_cache:
        cached_result, ts = _validate_cache[key]
        if _is_cache_valid(ts):
            logger.info("Validation cache hit")
            return cached_result

    system_prompt = """You are a clinical data quality analyst. Analyze the provided patient record
and identify data quality issues across four dimensions:
1. Completeness - are required fields present and populated?
2. Accuracy - are values within valid ranges? (e.g., BP, heart rate)
3. Timeliness - how current is the data?
4. Clinical Plausibility - are there clinically impossible or dangerous values?

Respond with ONLY valid JSON matching this exact schema:
{
  "ai_issues": [
    {"field": "string", "issue": "string", "severity": "high"|"medium"|"low"}
  ],
  "clinical_plausibility_score": 0-100,
  "ai_reasoning": "string"
}"""

    user_prompt = f"Patient Record:\n{json.dumps(record, indent=2, default=str)}"

    result = _call_openai_with_retry(system_prompt, user_prompt)
    if result:
        try:
            data = json.loads(result)
            _validate_cache[key] = (data, time.time())
            return data
        except Exception as e:
            logger.error(f"Failed to parse AI validation response: {e}")

    return None


# ── Shared OpenAI caller ─────────────────────────────────────────────────────
def _call_openai_with_retry(
    system_prompt: str,
    user_prompt: str,
    max_retries: int = 3,
) -> str | None:
    client = _get_client()
    delay = 1.0

    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1,
                max_tokens=1000,
                timeout=30,
                response_format={"type": "json_object"},
            )
            return response.choices[0].message.content
        except RateLimitError:
            logger.warning(f"Rate limited, retrying in {delay}s (attempt {attempt+1})")
            time.sleep(delay)
            delay *= 2
        except APIError as e:
            logger.error(f"OpenAI API error: {e}")
            return None

    logger.error("Max retries exceeded for OpenAI call")
    return None
