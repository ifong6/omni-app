from typing import Any

from pydantic import BaseModel, Field


class JobPattern(BaseModel):
    """Typed view of a job_storage/{PREFIX}_pattern.json file."""

    job_type: str = Field(description='Job type id from omni-staged.yaml job_types, e.g. "DESIGN".')
    detected_prefix: str = Field(description='Prefix string used to build job numbers, e.g. "JCP".')
    format_pattern: str = Field(default="", description="Human-readable summary; segments are the source of truth for rendering.")
    validation_regex: str
    segments: list[dict[str, Any]] = Field(default_factory=list)
    jobs: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Raw discovered jobs from the source file; informational, used by doc classifiers for example job_no lookup.",
    )
    source_file: str | None = None
