"""Job models for hierarchical job structure.

Jobs have a parent-child structure:
- Parent Job: Contains metadata and multiple JobItems
- JobItem: Individual work item under a parent job with generated job_no
"""

from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime


@dataclass
class JobItem:
    """Individual job item under a parent job."""

    no: str                    # Item number within parent (e.g., "1", "2")
    title: str                 # Job item description
    job_no: str                # Full generated job number (e.g., "JICP-25-01-1")

    def to_dict(self):
        """Convert to dictionary for JSON serialization."""
        return {
            'no': self.no,
            'title': self.title,
            'job_no': self.job_no
        }


@dataclass
class Job:
    """Parent job with multiple job items."""

    no: str                    # Parent job number (e.g., "01")
    title: str                 # Parent job/project name
    status: str                # "NEW" | "ACTIVE" | "COMPLETED" | "ON_HOLD"
    job_items: List[JobItem]   # List of job items under this parent
    created_at: Optional[datetime] = None

    def to_dict(self):
        """Convert to dictionary for JSON serialization."""
        return {
            'no': self.no,
            'title': self.title,
            'status': self.status,
            'job_items': [item.to_dict() for item in self.job_items],
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

    @property
    def total_items(self) -> int:
        """Get total number of job items under this parent job."""
        return len(self.job_items)
