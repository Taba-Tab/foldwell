"""All tables of the application."""

from app.models.base import Base
from app.models.catalog import DrivingTime, Item, ItemGroup, PriceRule, Refusal, StockChange, StockChangeKind, StockDay, Zone
from app.models.company import (
    Activity,
    Counter,
    Customer,
    LinkPurpose,
    LoginSession,
    Member,
    MemberRole,
    RequestKey,
    Setting,
    SignInLink,
    Workspace,
    WorkspaceKind,
)
from app.models.content import (
    AssistantCall,
    Draft,
    Email,
    EmailState,
    ErrorNote,
    EventIdea,
    GuideArticle,
    ImportBatch,
    ImportRow,
    Inquiry,
    InquiryState,
    Job,
    JobState,
    OldAddress,
    PageText,
    PageTextVersion,
    ProofRun,
    Question,
    RateHit,
    StoredFile,
    SystemNote,
)
from app.models.crew import (
    CrewAction,
    Damage,
    DamageState,
    OpenPoint,
    Photo,
    ReturnCount,
    Stop,
    StopKind,
    StopState,
    Trip,
    TripCrew,
    Truck,
)
from app.models.money import EntryKind, LedgerEntry, Payment, PaymentMessage, PaymentState, Refund, SimulatorPage
from app.models.orders import (
    ChangeRequest,
    Contract,
    Hold,
    HoldKind,
    Order,
    OrderLine,
    OrderState,
    OrderVersion,
    Plan,
    Reservation,
    ReservationState,
    ThreadMessage,
)

__all__ = [
    "Activity", "AssistantCall", "Base", "ChangeRequest", "Contract", "Counter", "CrewAction", "Customer", "Damage", "DamageState", "Draft",
    "DrivingTime", "Email", "EmailState", "EntryKind", "ErrorNote", "EventIdea", "GuideArticle", "Hold", "HoldKind", "ImportBatch", "ImportRow",
    "Inquiry", "InquiryState", "Item", "ItemGroup", "Job", "JobState", "LedgerEntry", "LinkPurpose", "LoginSession", "Member", "MemberRole",
    "OldAddress", "OpenPoint", "Order", "OrderLine", "OrderState", "OrderVersion", "PageText", "PageTextVersion", "Payment", "PaymentMessage",
    "PaymentState", "Photo", "Plan", "PriceRule", "ProofRun", "Question", "RateHit", "Refund", "Refusal", "RequestKey", "Reservation",
    "ReservationState", "ReturnCount", "Setting", "SignInLink", "SimulatorPage", "StockChange", "StockChangeKind", "StockDay", "Stop", "StopKind", "StopState",
    "StoredFile", "SystemNote", "ThreadMessage", "Trip", "TripCrew", "Truck", "Workspace", "WorkspaceKind", "Zone",
]  # fmt: skip
