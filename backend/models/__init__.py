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
from models.foundation import AuditLog, AuthToken, Tenant, User
from models.ieqas import (
    ClaimEvidenceFile,
    DeptFieldMap,
    DisclosureEvidenceFile,
    TenantBackup,
    DisclosureImport,
    DisclosureValue,
    DomesticTuitionInput,
    ExemptionRecord,
    LanguageScore,
    ReportFile,
    ReportInput,
    ReviewValue,
    RuleConfig,
    SchoolNameMap,
    SupplementInput,
    UploadUndo,
    TenantYear,
    VerdictResult,
    YearClosing,
    YearClosingFile,
)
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
    "AuthToken",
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
    # IEQAS v2.3
    "LanguageScore",
    "ExemptionRecord",
    "ClaimEvidenceFile",
    "DomesticTuitionInput",
    "DeptFieldMap",
    "DisclosureValue",
    "DisclosureImport",
    "DisclosureEvidenceFile",
    "TenantBackup",
    "SchoolNameMap",
    "RuleConfig",
    "ReportFile",
    "ReportInput",
    "ReviewValue",
    "SupplementInput",
    "UploadUndo",
    "TenantYear",
    "VerdictResult",
    "YearClosing",
    "YearClosingFile",
]
