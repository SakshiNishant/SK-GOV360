from app.models.identity import (
    User,
    Role,
    Permission,
    UserRole,
    TokenRevocation,
    LoginRateLimit,
)
from app.models.access_control import RolePermission, AuditLog
from app.models.constituency import Constituency, ConstituencyArea
from app.models.department import Department, DepartmentOffice
from app.models.grievance import Grievance
from app.models.scope_assignment import UserScopeAssignment
from app.models.office_task import OfficeTask, OfficeTaskStatusHistory, OfficeTaskAssignmentHistory, OfficeTaskDocument
from app.models.office_task_grievance import OfficeTaskGrievanceLink
from app.models.office_task_follow_up import OfficeTaskFollowUp
from app.models.news_monitoring import NewsSource, NewsItem
from app.models.news_ingestion import NewsIngestionJob, NewsFetchAttempt, NewsItemObservation
from app.models.issue_monitoring import IssueRecord, IssueObservation, IssueEvidenceLink, IssueStatusHistory, IssueTaskLink
from app.models.development_work import (
    DevelopmentWork,
    DevelopmentWorkStatusHistory,
    DevelopmentWorkProgressHistory,
    DevelopmentWorkMilestone,
    DevelopmentWorkDocument,
    DevelopmentWorkTask,
)
from app.models.document import (
    Document,
    DocumentVersion,
    DocumentChunk,
    DocumentCategory,
    DocumentTag,
    DocumentProcessingJob,
)

__all__ = [
    "User",
    "Role",
    "Permission",
    "UserRole",
    "TokenRevocation",
    "LoginRateLimit",
    "RolePermission",
    "AuditLog",
    "Document",
    "DocumentVersion",
    "DocumentChunk",
    "DocumentCategory",
    "DocumentTag",
    "DocumentProcessingJob",
    "Constituency",
    "ConstituencyArea",
    "Department",
    "DepartmentOffice",
    "Grievance",
    "UserScopeAssignment",
    "OfficeTask",
    "OfficeTaskStatusHistory",
    "OfficeTaskAssignmentHistory",
    "OfficeTaskDocument",
    "OfficeTaskGrievanceLink",
    "OfficeTaskFollowUp",
    "NewsSource",
    "NewsItem",
    "NewsIngestionJob",
    "NewsFetchAttempt",
    "NewsItemObservation",
    "IssueRecord",
    "IssueObservation",
    "IssueEvidenceLink",
    "IssueStatusHistory",
    "IssueTaskLink",
    "ContentDraft",
    "ContentVersion",
    "ContentApproval",
    "NotificationOutbox",
    "NotificationConsentRecord",
    "WhatsAppContact",
    "WhatsAppVerificationChallenge",
    "DevelopmentWork",
    "DevelopmentWorkStatusHistory",
    "DevelopmentWorkProgressHistory",
    "DevelopmentWorkMilestone",
    "DevelopmentWorkDocument",
    "DevelopmentWorkTask",
]


from app.models.social_content import ContentDraft, ContentVersion, ContentApproval
from app.models.notification_outbox import NotificationOutbox
from app.models.notification_consent import NotificationConsentRecord
from app.models.notification_delivery import WhatsAppContact, WhatsAppVerificationChallenge
