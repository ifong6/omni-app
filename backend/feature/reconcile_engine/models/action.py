"""Exception status state machine — defines valid status transitions."""

from enum import Enum


class ExceptionStatus(str, Enum):
    OPEN = "OPEN"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PENDING_DOCS = "PENDING_DOCS"
    IN_TRANSIT = "IN_TRANSIT"
    ESCALATED = "ESCALATED"


VALID_TRANSITIONS: dict[ExceptionStatus, set[ExceptionStatus]] = {
    ExceptionStatus.OPEN: {
        ExceptionStatus.APPROVED,
        ExceptionStatus.REJECTED,
        ExceptionStatus.PENDING_DOCS,
        ExceptionStatus.ESCALATED,
    },
    ExceptionStatus.PENDING_DOCS: {
        ExceptionStatus.APPROVED,
        ExceptionStatus.REJECTED,
        ExceptionStatus.ESCALATED,
    },
    ExceptionStatus.IN_TRANSIT: {
        ExceptionStatus.APPROVED,
        ExceptionStatus.REJECTED,
        ExceptionStatus.ESCALATED,
    },
    ExceptionStatus.ESCALATED: {
        ExceptionStatus.APPROVED,
        ExceptionStatus.REJECTED,
    },
    ExceptionStatus.APPROVED: set(),
    ExceptionStatus.REJECTED: set(),
}
