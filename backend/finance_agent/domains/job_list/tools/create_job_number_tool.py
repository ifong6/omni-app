import json
from typing import List, Dict, Any
from pydantic import BaseModel

from finance_agent.domains.job_list.job_numbering import current_yy, latest_seq, render_job_no
from util_services.prompt_registry import classify_job_type, find_job_type, job_type_ids


# ============================================================
# Input Schema
# ============================================================

class JobNumberItem(BaseModel):
    """Single job item for job number generation"""
    job_type: str  # a job type id from omni-staged.yaml job_types (e.g. "DESIGN")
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

def _ensure_list(input_val: Any) -> List[Dict[str, Any]]:
    """Parse LLM input which might be JSON string or list."""
    if isinstance(input_val, str):
        clean_str = input_val.replace("```json", "").replace("```", "").strip()
        if "\\" in clean_str:
            clean_str = clean_str.replace('\\"', '"')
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


def _fail(error: str) -> str:
    output = CreateJobNumberOutput(job_numbers=[], count=0, success=False, error=error)
    return json.dumps(output.model_dump(mode="json"), ensure_ascii=False)


# ---- main tool -------------------------------------------------------------

def create_job_number_tool(input_data: Any) -> str:
    """Generate job numbers for a batch of jobs (omni-staged.yaml -> job_types).

    One count per year shared by all job types: the next seq is +1 from the
    highest seq any job used this year (the job store is the truth). Jobs of the
    same type in one batch share a seq with item suffixes 1, 2, 3...; another
    type in the same batch takes the following seq.
    """
    print(f"[DEBUG][create_job_number_tool] Raw Input: {input_data}")

    try:
        if isinstance(input_data, CreateJobNumberInput):
            validated_jobs = input_data.jobs
        elif isinstance(input_data, dict) and "jobs" in input_data:
            validated_jobs = CreateJobNumberInput(**input_data).jobs
        elif isinstance(input_data, list):
            validated_jobs = [JobNumberItem(**job) for job in input_data]
        elif isinstance(input_data, str):
            raw_jobs = _ensure_list(input_data)
            validated_jobs = [JobNumberItem(**job) for job in raw_jobs]
        else:
            return _fail(f"Unsupported input type {type(input_data)}")
    except Exception as e:
        return _fail(f"Error parsing input: {e}")

    if not validated_jobs:
        return _fail("No jobs provided")

    yy = current_yy()
    batch: dict[str, dict[str, int]] = {}   # job type id -> {"seq", "item"}
    next_seq = latest_seq(yy) + 1
    generated: list[str] = []

    for job in validated_jobs:
        if find_job_type(job.job_type) is None and job.job_type.strip().lower() not in ("", "unknown"):
            return _fail(f"Unknown job_type '{job.job_type}'. Use one of {job_type_ids()}.")
        # Keywords in the title decide the type (omni-staged.yaml job_types);
        # the agent's job_type is only a fallback.
        jt = classify_job_type(job.job_title, job.job_type)
        if jt is None:
            return _fail(f"Could not decide the job type for '{job.job_title}'. Use one of {job_type_ids()}.")
        if jt.id not in batch:
            batch[jt.id] = {"seq": next_seq, "item": 0}
            next_seq += 1
        state = batch[jt.id]
        state["item"] += 1
        generated.append(render_job_no(jt, yy, state["seq"], state["item"]))

    print(f"[DEBUG] Generated numbers: {generated}")
    output = CreateJobNumberOutput(job_numbers=generated, count=len(generated), success=True)
    return json.dumps(output.model_dump(mode="json"), ensure_ascii=False)
