from datetime import datetime
import json
import re
from typing import List, Dict, Any
from pydantic import BaseModel
from database.supabase.db_connection import execute_query
from database.supabase.db_enum import DBTable_Enum


# ============================================================
# Input Schema
# ============================================================

class JobNumberItem(BaseModel):
    """Single job item for job number generation"""
    job_type: str  # "inspection" or "design"
    job_title: str


class CreateJobNumberInput(BaseModel):
    """Input schema for create_job_number_tool"""
    jobs: List[JobNumberItem]


# ============================================================
# Output Schema
# ============================================================

class CreateJobNumberOutput(BaseModel):
    """Output schema for create_job_number_tool"""
    job_numbers: List[str]
    count: int
    success: bool
    error: str | None = None


# ---- helpers ------ #

def _current_year_2() -> str:
    """Get current year as 2-digit string (e.g., '26' for 2026)."""
    return datetime.now().strftime("%y")


def _table_for_prefix(prefix: str) -> str:
    # Maps JCP -> Design Table, JICP -> Inspection Table
    return DBTable_Enum.DESIGN_JOB_TABLE if prefix == "JCP" \
        else DBTable_Enum.INSPECTION_JOB_TABLE


def _latest_seq_for_year(prefix: str, yy: str) -> int:
    """
    Look at the Database to find the last used 'Job Sequence' (Middle Number).
    e.g. if DB has 'JCP-26-04-1', this returns 4.
    """
    table = _table_for_prefix(prefix)
    pattern = f"{prefix}-{yy}-%"

    print(f"[DEBUG][_latest_seq_for_year] Table: {table}, Pattern: {pattern}")

    # Order by ID DESC to get the absolute last entry created
    rows = execute_query(
        query=f"""
            SELECT job_no
            FROM {table}
            WHERE job_no LIKE %s
            ORDER BY id DESC
            LIMIT 1;
        """,
        params=(pattern,),
        fetch_results=True,
    )

    print(f"[DEBUG][_latest_seq_for_year] Query result: {rows}")

    if not rows:
        print(f"[DEBUG][_latest_seq_for_year] No rows found, returning 0")
        return 0

    job_no = rows[0].get("job_no", "")
    print(f"[DEBUG][_latest_seq_for_year] Latest job_no: {job_no}")

    # Expected format: PREFIX-YY-SEQ-SUFFIX (e.g. JCP-26-04-1)
    parts = job_no.split("-")

    # Safety check: ensure format matches
    if len(parts) >= 3 and parts[1] == yy:
        try:
            seq = int(parts[2])
            print(f"[DEBUG][_latest_seq_for_year] Extracted seq: {seq}")
            return seq
        except ValueError:
            print(f"[DEBUG][_latest_seq_for_year] Failed to parse seq from: {parts[2]}")
            return 0

    print(f"[DEBUG][_latest_seq_for_year] Format mismatch, parts: {parts}")
    return 0


def _ensure_list(input_val: Any) -> List[Dict[str, Any]]:
    """Helper to parse LLM input which might be JSON string or list"""
    if isinstance(input_val, str):
        # Remove markdown code blocks
        clean_str = input_val.replace("```json", "").replace("```", "").strip()

        # Fix escaped quotes from LangChain (e.g., {\"key\":\"value\"} -> {"key":"value"})
        # This handles the case where LangChain passes JSON as a string with escaped quotes
        if '\\' in clean_str:
            # Replace escaped quotes: \" -> "
            clean_str = clean_str.replace('\\"', '"')
            # Remove any outer quotes if the whole string was quoted
            if clean_str.startswith('"') and clean_str.endswith('"'):
                clean_str = clean_str[1:-1]

        try:
            return json.loads(clean_str)
        except json.JSONDecodeError as e:
            print(f"[DEBUG] JSON parse failed: {e}, input was: {clean_str[:200]}")
            return []
    if isinstance(input_val, list):
        return input_val
    return []


# ---- main tool -------------------------------------------------------------

def create_job_number_tool(input_data: Any) -> str:
    """
    Generate job numbers for a batch of jobs.

    Args:
        input_data: Can be:
            - CreateJobNumberInput schema with jobs list
            - List of dicts with job_type and job_title
            - JSON string of the above

    Returns:
        JSON string with CreateJobNumberOutput structure containing job_numbers, count, success, and error fields

    LOGIC:
    1. Determine Job Type (Design=JCP, Inspection=JICP).
    2. Get 'Next Sequence' from Database (Last Row + 1).
    3. All jobs in THIS list get that SAME Sequence.
    4. Suffixes increment (-1, -2, -3) based on the order in THIS list.

    Example Input: 2 Design Jobs (Title A, Title B)
    DB Last Row: JCP-26-04-1
    Output: '{"job_numbers": ["JCP-26-05-1", "JCP-26-05-2"], "count": 2, "success": true, "error": null}'
    """
    print(f"[DEBUG][create_job_number_tool] Raw Input: {input_data}")
    print(f"[DEBUG][create_job_number_tool] Input type: {type(input_data)}")

    # Parse and validate input using schema
    try:
        if isinstance(input_data, CreateJobNumberInput):
            validated_jobs = input_data.jobs
        elif isinstance(input_data, dict) and "jobs" in input_data:
            validated_input = CreateJobNumberInput(**input_data)
            validated_jobs = validated_input.jobs
        elif isinstance(input_data, list):
            # List of dicts
            validated_jobs = [JobNumberItem(**job) for job in input_data]
        elif isinstance(input_data, str):
            # JSON string - parse then validate
            raw_jobs = _ensure_list(input_data)
            validated_jobs = [JobNumberItem(**job) for job in raw_jobs]
        else:
            output = CreateJobNumberOutput(
                job_numbers=[], count=0, success=False,
                error=f"Unsupported input type {type(input_data)}"
            )
            return json.dumps(output.model_dump(mode="json"), ensure_ascii=False)
    except Exception as e:
        output = CreateJobNumberOutput(
            job_numbers=[], count=0, success=False,
            error=f"Error parsing input: {str(e)}"
        )
        return json.dumps(output.model_dump(mode="json"), ensure_ascii=False)

    print(f"[DEBUG][create_job_number_tool] Validated jobs: {validated_jobs}")
    print(f"[DEBUG][create_job_number_tool] Number of jobs: {len(validated_jobs)}")

    if not validated_jobs:
        output = CreateJobNumberOutput(
            job_numbers=[], count=0, success=False,
            error="No jobs provided"
        )
        return json.dumps(output.model_dump(mode="json"), ensure_ascii=False)

    yy = _current_year_2()

    # Store the calculated Project Sequence for this batch to ensure consistency
    # Key: 'DESIGN' | 'INSPECTION'
    # Value: The Integer Sequence (e.g., 5)
    batch_base_seq = {}

    # Store the Suffix counter for this batch
    # Key: 'DESIGN' | 'INSPECTION'
    # Value: Current suffix count (starts at 0)
    batch_suffix_counter = {}

    generated_job_numbers: List[str] = []

    for job in validated_jobs:
        # 1. Identify Type and Prefix
        raw_type = job.job_type.strip().upper()

        if raw_type == "DESIGN":
            jt = "DESIGN"
            prefix = "JCP"
        else:
            jt = "INSPECTION"
            prefix = "JICP"

        # 2. Determine the Base Sequence (Middle Number)
        # We only do this ONCE per job type for the whole list.
        if jt not in batch_base_seq:
            last_db_seq = _latest_seq_for_year(prefix, yy)
            new_seq = last_db_seq + 1
            batch_base_seq[jt] = new_seq
            batch_suffix_counter[jt] = 0  # Reset suffix for this new project
            print(f"[DEBUG] Type: {jt} | DB Last Seq: {last_db_seq} | New Batch Seq: {new_seq}")

        # 3. Calculate Suffix (Last Number)
        # Increment based on user input list position
        batch_suffix_counter[jt] += 1

        seq = batch_base_seq[jt]
        suffix = batch_suffix_counter[jt]

        # 4. Generate String: JCP-26-05-1, JCP-26-05-2
        job_number = f"{prefix}-{yy}-{seq:02d}-{suffix}"

        generated_job_numbers.append(job_number)

    print(f"[DEBUG] Generated numbers: {generated_job_numbers}")
    output = CreateJobNumberOutput(
        job_numbers=generated_job_numbers,
        count=len(generated_job_numbers),
        success=True
    )
    return json.dumps(output.model_dump(mode="json"), ensure_ascii=False)