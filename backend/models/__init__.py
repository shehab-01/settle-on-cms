"""Import every ORM model here so `Base.metadata` is fully populated before
Alembic autogenerate runs (alembic/env.py does `import models`).
"""

from database import Base
from models.domain import (
    DropoutRecord,
    IllegalStayConfirmation,
    LawEducationCompletion,
    Student,
    TopikScore,
    TuitionRecord,
    VisaRecord,
)
from models.foundation import AuditLog, Tenant, User
from models.operations import UploadBatch
from models.rule_engine import (
    Indicator,
    IndicatorResult,
    IndicatorThreshold,
    RiskStatusRule,
)

__all__ = [
    "Base",
    # foundation
    "Tenant",
    "User",
    "AuditLog",
    # rule engine
    "Indicator",
    "IndicatorThreshold",
    "RiskStatusRule",
    "IndicatorResult",
    # domain
    "Student",
    "IllegalStayConfirmation",
    "VisaRecord",
    "DropoutRecord",
    "LawEducationCompletion",
    "TuitionRecord",
    "TopikScore",
    # operations
    "UploadBatch",
]
