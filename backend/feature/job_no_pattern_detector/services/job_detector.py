import logging
import re
from collections import Counter
from typing import List
from datetime import datetime
from pydantic import BaseModel, Field

from models.job import Job, JobItem
from util_services.llm_wrapper import invoke_llm

logger = logging.getLogger(__name__)


# ------------------------------------------------------------ #
#                      LLM Response Schema                     #
# ------------------------------------------------------------ #

class JobItemSchema(BaseModel):
    """Schema for individual job item in LLM response."""
    no: str = Field(description="Item number within parent (e.g., '1', '2')")
    title: str = Field(description="Job item description")
    job_no: str = Field(description="Generated job number (e.g., 'JICP-25-01-1')")


class JobSchema(BaseModel):
    """Schema for parent job in LLM response."""
    no: str = Field(description="Parent job number (e.g., '01')")
    title: str = Field(description="Parent job/project name")
    status: str = Field(default="NEW", description="Job status: NEW, ACTIVE, COMPLETED, ON_HOLD")
    job_items: List[JobItemSchema] = Field(description="List of job items under this parent")


class JobDetectionResponse(BaseModel):
    """LLM response schema for job detection."""
    jobs: List[JobSchema] = Field(description="List of detected parent jobs with items")


# ------------------------------------------------------------ #
#                      Public API                              #
# ------------------------------------------------------------ #

def _detect_job_prefix(markdown: str, llm_jobs: List[Job]) -> str:
    """
    Detect job number prefix from markdown table or LLM response.

    Tries to identify the company/document prefix from:
    1. First job number in LLM response
    2. Markdown table content
    3. Falls back to "JOB" if unable to detect

    Args:
        markdown: Markdown table content
        llm_jobs: List of Job objects from LLM

    Returns:
        str: Detected prefix (e.g., "JICP", "INV", "Q")
    """
    # Strategy 1: Extract from first job_no in LLM response
    if llm_jobs and llm_jobs[0].job_items:
        first_job_no = llm_jobs[0].job_items[0].job_no
        parts = first_job_no.split('-')
        if parts:
            # Check if first part looks like a prefix (all caps, 2-5 chars)
            prefix = parts[0]
            if prefix.isupper() and 2 <= len(prefix) <= 5:
                logger.info(f"Detected prefix from LLM response: {prefix}")
                return prefix

    # Strategy 2: Extract from markdown table (look for patterns)
    # Look for patterns like "JICP-", "INV-", "Q-" in markdown
    prefix_pattern = r'\b([A-Z]{2,5})-\d'
    matches = re.findall(prefix_pattern, markdown)
    if matches:
        # Use most common prefix
        most_common = Counter(matches).most_common(1)[0][0]
        logger.info(f"Detected prefix from markdown: {most_common}")
        return most_common

    # Fallback
    logger.warning("Unable to detect prefix, using default 'JOB'")
    return "JOB"


async def detect_jobs(
    markdown_table: str,
    current_year: str = "25",
    llm_model: str | None = None
) -> tuple[List[Job], str]:
    """
    Extract hierarchical job structure from markdown table using LLM.

    Args:
        markdown_table: Markdown-formatted table containing job data
        current_year: Year code for job number generation (default: "25" for 2025)
        llm_model: Optional LLM model override

    Returns:
        Tuple of (jobs, detected_prefix):
            - jobs: List of Job objects with validated job numbers
            - detected_prefix: Detected job type prefix (e.g., "JICP", "INV", "Q")

    Raises:
        ValueError: If LLM returns invalid data or parsing fails
        LLMRetryException: If LLM invocation fails after retries
    """
    logger.info("[STEP 3] Building LLM prompt for job structure extraction")

    # Step 3: Invoke LLM to extract structure
    prompt = _build_detection_prompt(markdown_table, current_year)

    logger.info(f"[STEP 3] Invoking LLM (model={llm_model or 'default'}) with structured output → JobDetectionResponse")
    logger.debug(f"[STEP 3] Prompt:\n{prompt}")

    try:
        response: JobDetectionResponse = invoke_llm(
            prompt=prompt,
            response_model=JobDetectionResponse,
            llm_model=llm_model
        )

        logger.info(f"[STEP 3] LLM response received — {len(response.jobs)} raw jobs extracted")
        logger.debug(f"[STEP 3] Raw LLM response: {response.model_dump_json(indent=2)}")

    except Exception as e:
        logger.error(f"[STEP 3] LLM invocation failed: {e}")
        raise ValueError(f"Failed to detect jobs from table: {str(e)}") from e

    # Step 4: Convert Pydantic models to dataclasses
    logger.info(f"[STEP 4] Converting {len(response.jobs)} LLM schemas → Job dataclass objects")
    jobs = _convert_to_job_objects(response.jobs)
    logger.info(f"[STEP 4] Converted {len(jobs)} parent jobs with {sum(j.total_items for j in jobs)} total items")

    for job in jobs:
        logger.debug(f"[STEP 4]   Job {job.no}: {job.title} ({job.total_items} items)")

    # Step 5: Detect prefix from markdown/LLM response
    logger.info("[STEP 5] Detecting job number prefix from LLM response and markdown content")
    detected_prefix = _detect_job_prefix(markdown_table, jobs)
    logger.info(f"[STEP 5] Prefix detected: \"{detected_prefix}\"")

    # Step 6: Validate and regenerate job numbers with detected prefix
    logger.info(f"[STEP 6] Validating and regenerating job numbers with prefix \"{detected_prefix}\" (year={current_year})")
    jobs = validate_job_numbers(jobs, current_year, detected_prefix=detected_prefix)
    logger.info(f"[STEP 6] Job numbers validated — pattern: {detected_prefix}-{current_year}-PP-II")

    return jobs, detected_prefix


def validate_job_numbers(jobs: List[Job], current_year: str = "25", detected_prefix: str = "JOB") -> List[Job]:
    """
    Validate and regenerate job numbers following {PREFIX}-YY-PP-II pattern.

    Pattern breakdown:
    - PREFIX: Detected prefix (e.g., "JICP", "INV", "Q")
    - YY: Year (e.g., "25" for 2025)
    - PP: Parent job number, zero-padded (e.g., "01", "02")
    - II: Item number within parent (e.g., "1", "2", "10")

    Args:
        jobs: List of Job objects
        current_year: Year code for job number generation
        detected_prefix: Prefix detected from document (default: "JOB")

    Returns:
        List of Job objects with validated job numbers
    """
    for job in jobs:
        # Zero-pad parent number: "1" -> "01"
        parent_no = job.no.zfill(2)

        for item in job.job_items:
            # Generate expected job number with DETECTED prefix (not hardcoded)
            expected_job_no = f"{detected_prefix}-{current_year}-{parent_no}-{item.no}"

            # Fix if job_no doesn't match pattern
            if item.job_no != expected_job_no:
                logger.debug(
                    f"Regenerating job_no for {item.title}: "
                    f"{item.job_no} -> {expected_job_no}"
                )
                item.job_no = expected_job_no

    return jobs


# ------------------------------------------------------------ #
#                      Private Helpers                         #
# ------------------------------------------------------------ #

def _build_detection_prompt(markdown_table: str, current_year: str) -> str:
    """
    Build LLM prompt for job structure extraction.

    Args:
        markdown_table: Input table in markdown format
        current_year: Year code for job number generation

    Returns:
        Formatted prompt string
    """
    return f"""You are a job list parser. Extract all jobs from this table into a hierarchical structure.

STRUCTURE RULES:
1. Parent jobs have a "No." (like 01, 02, 03) and a "Job Title" / "Project Name"
2. Child job items are numbered (1, 2, 3, etc.) under each parent job
3. Each job item gets a "Job No." following this pattern: PREFIX-YY-PP-II
   - PREFIX: Detect from existing job numbers in the table OR use document type abbreviation (e.g., "JICP", "INV", "Q")
   - YY: Year = {current_year}
   - PP: Parent job number (zero-padded, e.g., 01, 02)
   - II: Item number (e.g., 1, 2, 3)

STATUS VALUES:
- NEW: Newly created job (default)
- ACTIVE: Currently in progress
- COMPLETED: Finished
- ON_HOLD: Temporarily paused

INPUT TABLE:
{markdown_table}

INSTRUCTIONS:
1. Parse all parent jobs and their child items
2. Extract titles in both English and original language if present
3. Generate job numbers using the detected prefix pattern: PREFIX-{current_year}-PP-II
4. Set status to "NEW" unless explicitly stated otherwise in the table
5. Return a valid JSON structure matching the schema

IMPORTANT: Detect the prefix from the table content if present (e.g., if you see "JICP-25-01-1", use "JICP" as prefix).
If no prefix is present, infer from the document type (e.g., "INV" for invoices, "Q" for quotations).

Focus on accuracy - extract exactly what's in the table without adding assumptions."""


def _convert_to_job_objects(job_schemas: List[JobSchema]) -> List[Job]:
    """
    Convert Pydantic schemas to dataclass Job objects.

    Args:
        job_schemas: List of JobSchema from LLM response

    Returns:
        List of Job dataclass objects
    """
    jobs = []

    for job_schema in job_schemas:
        # Convert JobItemSchema to JobItem dataclasses
        job_items = [
            JobItem(
                no=item.no,
                title=item.title,
                job_no=item.job_no
            )
            for item in job_schema.job_items
        ]

        # Create Job dataclass
        job = Job(
            no=job_schema.no,
            title=job_schema.title,
            status=job_schema.status,
            job_items=job_items,
            created_at=datetime.now()
        )

        jobs.append(job)

    return jobs
