from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import reconcile, validate

settings = get_settings()

app = FastAPI(
    title="Clinical Data Reconciliation Engine",
    description="AI-powered medication reconciliation and patient data quality validation API.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ─────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(reconcile.router)
app.include_router(validate.router)


@app.get("/", tags=["Health"])
async def root():
    return {
        "service": "Clinical Data Reconciliation Engine",
        "status": "healthy",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok"}
