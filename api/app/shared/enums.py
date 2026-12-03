from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "ADMIN"
    DOCTOR = "DOCTOR"
    PATIENT = "PATIENT"


class ToothSurface(StrEnum):
    OCCLUSAL = "OCCLUSAL"
    MESIAL = "MESIAL"
    DISTAL = "DISTAL"
    BUCCAL = "BUCCAL"
    LINGUAL = "LINGUAL"
    FULL_TOOTH = "FULL_TOOTH"


class OdontogramEntryType(StrEnum):
    FINDING = "FINDING"
    PLANNED = "PLANNED"
    COMPLETED = "COMPLETED"


class TreatmentPlanStatus(StrEnum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class TreatmentPlanItemStatus(StrEnum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class AppointmentOrigin(StrEnum):
    PATIENT_REQUEST = "PATIENT_REQUEST"
    DOCTOR_ORDER = "DOCTOR_ORDER"


class AppointmentStatus(StrEnum):
    REQUESTED = "REQUESTED"
    CONFIRMED = "CONFIRMED"
    IN_PROGRESS = "IN_PROGRESS"
    ATTENDED = "ATTENDED"
    NO_SHOW = "NO_SHOW"
    CANCELLED = "CANCELLED"


class TriagePriority(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class PaymentMethod(StrEnum):
    CASH = "CASH"
    MOBILE_PAYMENT = "MOBILE_PAYMENT"
    POS_CARD = "POS_CARD"
    BANK_TRANSFER = "BANK_TRANSFER"
    OTHER = "OTHER"


class PaymentStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class BillingTargetType(StrEnum):
    CHARGE = "CHARGE"
    CREDIT = "CREDIT"

class BillingSourceType(StrEnum):
    APPOINTMENT = "APPOINTMENT"
    TREATMENT_PLAN = "TREATMENT_PLAN"

class PaymentCoverageStatus(StrEnum):
    UNPAID = "UNPAID"
    PARTIAL = "PARTIAL"
    PAID = "PAID"

class ReminderType(StrEnum):
    BEFORE_24H = "24H_BEFORE"
    BEFORE_2H = "2H_BEFORE"


class ReminderChannel(StrEnum):
    EMAIL = "EMAIL"
    WHATSAPP_LINK = "WHATSAPP_LINK"


class ReminderStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    CONFIRMED_BY_PATIENT = "CONFIRMED_BY_PATIENT"
    CANCELLED_BY_PATIENT = "CANCELLED_BY_PATIENT"
    FAILED = "FAILED"