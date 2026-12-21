import enum


class OrderStatus(str, enum.Enum):
    PENDING_PAYMENT = "pending_payment"
    RECEIPT_SUBMITTED = "receipt_submitted"
    PAYMENT_APPROVED = "payment_approved"
    WAITING_PROCUREMENT = "waiting_procurement"
    CONFIG_PURCHASED = "config_purchased"
    CONFIG_DELIVERED = "config_delivered"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REFUND_PENDING = "refund_pending"
    REFUNDED = "refunded"


class PaymentStatus(str, enum.Enum):
    UNPAID = "unpaid"
    AWAITING_REVIEW = "awaiting_review"   # در انتظار بررسی مدیر
    APPROVED = "approved"
    REJECTED = "rejected"


class AdminRole(str, enum.Enum):
    OWNER = "owner"
    OPERATOR = "operator"
    SUPPORT = "support"


class FeedbackStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class TicketStatus(str, enum.Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    WAITING_CUSTOMER = "waiting_customer"
    RESOLVED = "resolved"
    CLOSED = "closed"


class TxType(str, enum.Enum):
    REVENUE = "revenue"
    SUPPLIER_COST = "supplier_cost"
    EXPENSE = "expense"
    REFUND = "refund"
