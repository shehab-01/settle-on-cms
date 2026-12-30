import logging

from fastapi import FastAPI
from pydantic import BaseModel
from contextlib import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware

from database import engine, Base
from api.routers import test_router
from api.routers.illegal_stay import router as illegal_stay_router
from api.routers.visa import router as visa_router
from api.routers.uploads import router as uploads_router
from api.routers.indicators import router as indicators_router
from api.routers.admin import router as admin_router
from api.routers.students import router as students_router
from api.routers.tenant import router as tenant_router
from api.routers.dropout import router as dropout_router
from api.routers.tuition import router as tuition_router
from api.routers.law_education import router as law_education_router
from api.routers.language import router as language_router
from api.routers.nationality import router as nationality_router
from api.routers.evidence import router as evidence_router
from api.routers.operations import router as operations_router
from api.routers.users import router as users_router
from api.routers.operator import router as operator_router
from api.routers.auth import router as auth_router
from api.routers.history import router as history_router
from api.routers.home import router as home_router
from api.routers.notifications import router as notifications_router
from api.routers.student_records import router as student_records_router
from api.routers.ieqas import router as ieqas_router
from api.routers.ieqas_inputs import router as ieqas_inputs_router
from api.routers.ieqas_claims import router as ieqas_claims_router
from api.routers.ieqas_checks import router as ieqas_checks_router
from api.routers.qualitative import router as qualitative_router
from api.routers.reports import router as reports_router
from api.routers.submission import router as submission_router
from api.routers.targets import router as targets_router
from api.mailer import smtp_configured
import config

log = logging.getLogger("cms")


class HealthCheck(BaseModel):
    status: str = "ok"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema is owned by Alembic migrations (see backend/alembic).
    # async with engine.begin() as conn:
    #     await conn.run_sync(Base.metadata.create_all)
    print("Database connected")
    if config.SESSION_SECRET_IS_EPHEMERAL:
        log.warning(
            "SESSION_SECRET is not set: using a random one for this process. "
            "Everyone is signed out on every restart. Set SESSION_SECRET in .env."
        )
    if not smtp_configured():
        log.warning(
            "SMTP is not configured (SMTP_HOST/SMTP_USERNAME): invite and reset "
            "emails will NOT be sent. Links are logged / shown to the admin instead."
        )
    yield
    await engine.dispose()
    print("Database disconnected")


app = FastAPI(
    title="settle-on-cms",
    description="A complete example with Pydantic, Router, and CORS",
    version="1.0.0",
    lifespan=lifespan,
)

origins = [
    "http://localhost",
    "http://localhost:2020",
    config.FRONTEND_URL,
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(origins)),  # dedupe, preserve order
    allow_credentials=True,
    allow_methods=["*"],  # includes PATCH (the approval UI) + OPTIONS preflight
    allow_headers=["*"],
)

app.include_router(test_router.router, tags=["Test Router"])
app.include_router(illegal_stay_router)
app.include_router(visa_router)
app.include_router(uploads_router)
app.include_router(indicators_router)
app.include_router(admin_router)
app.include_router(students_router)
app.include_router(tenant_router)
app.include_router(dropout_router)
app.include_router(tuition_router)
app.include_router(law_education_router)
app.include_router(language_router)
app.include_router(nationality_router)
app.include_router(evidence_router)
app.include_router(operations_router)
app.include_router(users_router)
app.include_router(operator_router)
app.include_router(auth_router)
app.include_router(history_router)
app.include_router(home_router)
app.include_router(notifications_router)
app.include_router(student_records_router)
app.include_router(ieqas_router)
app.include_router(ieqas_inputs_router)
app.include_router(ieqas_claims_router)
app.include_router(ieqas_checks_router)
app.include_router(qualitative_router)
app.include_router(reports_router)
app.include_router(submission_router)
app.include_router(targets_router)


@app.get("/", tags=["Root"])
async def read_root():
    """Root endpoint to confirm the API is running."""
    return {"message": "Welcome to the API!"}


@app.get("/health", response_model=HealthCheck, tags=["Health"])
async def health_check():
    """Returns ok if the app is healthy."""
    return HealthCheck(status="ok")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=3030, reload=True)
