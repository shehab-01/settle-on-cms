"""Import every ORM model here so `Base.metadata` is fully populated before
Alembic autogenerate runs (alembic/env.py does `import models`).
"""

from database import Base
from models.domain import (
    DropoutRecord,
    IllegalStayConfirmation,
    LawEducationCompletion,
    LawEducationSession,
    Student,
    TopikScore,
    TuitionRecord,
    VisaChangeRequest,
    VisaRecord,
    AttendanceRecord,
    CounselingRecord,
)
from models.foundation import AuditLog, RefreshToken, Tenant, User
from models.operations import (
    ActionRecord,
    Complaint,
    ComplianceMilestone,
    EvidenceItem,
    SupplementRequest,
    TenantEvent,
    UploadBatch,
    UploadMappingProfile,
)
from models.risk import RiskRule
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
    "RefreshToken",
    # rule engine
    "Indicator",
    "IndicatorThreshold",
    "RiskStatusRule",
    "IndicatorResult",
    # domain
    "Student",
    "IllegalStayConfirmation",
    "VisaRecord",
    "VisaChangeRequest",
    "DropoutRecord",
    "LawEducationCompletion",
    "LawEducationSession",
    "TuitionRecord",
    "TopikScore",
    "AttendanceRecord",
    "CounselingRecord",
    "RiskRule",
    # operations
    "UploadBatch",
    "UploadMappingProfile",
    "EvidenceItem",
    "Complaint",
    "SupplementRequest",
    "ActionRecord",
    "TenantEvent",
    "ComplianceMilestone",
]
