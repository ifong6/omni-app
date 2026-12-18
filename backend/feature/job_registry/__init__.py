"""Workspace-discovered job lists (data_local_storage/job_storage/*_pattern.json).

Job types, prefixes and job-number format are defined in omni-staged.yaml ->
job_types (see finance_agent/domains/job_list/job_numbering.py). The pattern
files are only read for their discovered example jobs (doc classifier context).
"""

from feature.job_registry.loader import load_all_patterns
from feature.job_registry.models import JobPattern

__all__ = ["JobPattern", "load_all_patterns"]
