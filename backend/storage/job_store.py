"""In-memory storage for jobs (MVP implementation).

Simple in-memory storage using a dictionary. No database dependency.
Global singleton instance for easy access across the application.

Future: Migrate to Supabase for persistent storage.
"""

from typing import Dict, List, Optional
import sys
from pathlib import Path

# Add parent directory to path to import models
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from models.job import Job


class InMemoryJobStore:
    """Simple in-memory storage for MVP - no database needed."""

    def __init__(self):
        self._jobs: Dict[str, Job] = {}  # Key: job.no

    def save_job(self, job: Job) -> Job:
        """Save or update a job.

        Args:
            job: Job instance to save

        Returns:
            The saved job instance
        """
        self._jobs[job.no] = job
        return job

    def get_job(self, job_no: str) -> Optional[Job]:
        """Get job by parent job number.

        Args:
            job_no: Parent job number (e.g., "01")

        Returns:
            Job instance if found, None otherwise
        """
        return self._jobs.get(job_no)

    def list_jobs(self) -> List[Job]:
        """Get all jobs.

        Returns:
            List of all Job instances
        """
        return list(self._jobs.values())

    def save_batch(self, jobs: List[Job]) -> List[Job]:
        """Save multiple jobs at once.

        Args:
            jobs: List of Job instances to save

        Returns:
            List of saved Job instances
        """
        for job in jobs:
            self._jobs[job.no] = job
        return jobs

    def clear(self):
        """Clear all jobs (for testing)."""
        self._jobs.clear()


# Global instance (singleton pattern)
job_store = InMemoryJobStore()
