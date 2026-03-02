from typing import Any, Dict, Optional
import json
from app.finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from app.finance_agent.utils.constants import JobType, JobStatus, JobFields, ErrorMessages
from app.finance_agent.repository.design_job_repo import DesignJobRepo
from app.finance_agent.repository.inspection_job_repo import InspectionJobRepo
from app.finance_agent.models.job import JobCreate, JobRow, CreateJobResponse

# ============================================================================
# Business Logic Functions
# ============================================================================

def _validate_and_normalize_job_data(
    params: Dict[str, Any]
) -> tuple[JobCreate, str]:
    """
    Validate and normalize job creation parameters.

    Args:
        params: Raw job parameters from tool input

    Returns:
        Tuple of (JobCreate TypedDict, job_type string)

    Raises:
        ValueError: If validation fails
    """
    # Validate required fields
    company_id = params.get('company_id')
    if not company_id:
        raise ValueError("company_id is required")

    job_type = params.get('job_type')
    if not job_type:
        raise ValueError("job_type is required")

    job_title = params.get('job_title')
    if not job_title:
        raise ValueError("job_title is required")

    # Normalize job type to uppercase
    job_type_normalized = job_type.strip().upper()

    # Validate job type is either DESIGN or INSPECTION
    if job_type_normalized not in [JobType.DESIGN, JobType.INSPECTION]:
        raise ValueError(f"job_type must be 'DESIGN' or 'INSPECTION', got '{job_type}'")

    # Build JobCreate TypedDict
    # NOTE: status, quotation_status, quotation_issued_at have database defaults
    # NOTE: 'type' field not included - table name (design_job/inspection_job) indicates job type
    job_data: JobCreate = {
        'company_id': company_id,
        'title': job_title,
        'status': 'NEW'  # type: ignore - must match database enum exactly
    }

    # Add optional job_no if provided
    if params.get('job_no'):
        job_data['job_no'] = params.get('job_no')

    return job_data, job_type_normalized


def _validate_job_in_database(
    job_row: JobRow,
    job_type: str,
    repo: DesignJobRepo | InspectionJobRepo
) -> str:
    """
    Validate that the job was successfully persisted in the database.

    Args:
        job_row: Created job record from database
        job_type: Job type (DESIGN or INSPECTION)
        repo: Repository instance to use for validation query

    Returns:
        JSON string with CreateJobResponse structure
    """
    # Validate by querying the job_no in the database
    job_no = job_row.get('job_no')
    validated = False

    if job_no:
        # Query database to verify the job exists with this job_no
        verification_result = repo.find_by_job_no(job_no)
        validated = verification_result is not None
    else:
        # If no job_no, validate by ID
        verification_result = repo.find_by_id(job_row['id'])
        validated = verification_result is not None

    if validated:
        message = f"Successfully created and validated {job_type} job"
        status_code = 200
    else:
        message = f"Job created but validation failed for {job_type} job"
        status_code = 500

    response = CreateJobResponse(
        status_code=status_code,
        success=validated,
        message=message,
        job_no=job_row.get('job_no'),
        title=job_row.get('title'),
        validated=validated
    )

    # Use hybrid approach to keep Chinese characters readable
    return json.dumps(response.model_dump(mode="json"), ensure_ascii=False)

# ============================================================================
# Main Tool Function
# ============================================================================

def create_job_tool(tool_input: Any) -> str:
    """
    Create a new job for a company. Get company_id first using get_company_id_tool.

    IMPORTANT: Jobs are stored in separate tables based on type:
    - DESIGN jobs -> Finance.design_job table (via DesignJobRepo)
    - INSPECTION jobs -> Finance.inspection_job table (via InspectionJobRepo)

    Args:
        tool_input: {"company_id": int, "job_type": str, "job_title": str, "job_no": str (optional)}
            - job_type: Must be "DESIGN" or "INSPECTION"
            - status: Set automatically by database to "New"

    Returns:
        JSON string with CreateJobResponse structure:
            - success: bool indicating if job was created and validated
            - message: str describing the outcome
            - job_no: str | None with the job number
            - title: str | None with the job title
            - validated: bool indicating if job was verified in database

    Examples:
        >>> create_job_tool({"company_id": 5, "job_type": "DESIGN", "job_title": "空調系統設計", "job_no": "JCP-25-01-1"})
        '{"success": true, "message": "Successfully created and validated DESIGN job", "job_no": "JCP-25-01-1", "title": "空調系統設計", "validated": true}'

        >>> create_job_tool({"company_id": 3, "job_type": "INSPECTION", "job_title": "消防安全檢查", "job_no": "JICP-25-01-1"})
        '{"success": true, "message": "Successfully created and validated INSPECTION job", "job_no": "JICP-25-01-1", "title": "消防安全檢查", "validated": true}'
    """
    try:
        # Parse and validate input
        params = parse_tool_input(
            tool_input,
            required_keys=['company_id', 'job_type', 'job_title'],
            tool_name="create_job_tool"
        )

        # Validate and normalize job data
        try:
            job_data, job_type = _validate_and_normalize_job_data(params)

        except ValueError as e:
            response = CreateJobResponse(
                status_code=400,
                success=False,
                message=f"Error: {str(e)}",
                validated=False
            )
            return json.dumps(response.model_dump(mode="json"), ensure_ascii=False)

        # Use appropriate repository based on job type
        repo: DesignJobRepo | InspectionJobRepo
        if job_type == JobType.DESIGN:
            repo = DesignJobRepo()
            job_row = repo.create(job_data)
        elif job_type == JobType.INSPECTION:
            repo = InspectionJobRepo()
            job_row = repo.create(job_data)
        else:
            response = CreateJobResponse(
                status_code=400,
                success=False,
                message=f"Error: Invalid job_type '{job_type}'. Must be 'DESIGN' or 'INSPECTION'",
                validated=False
            )
            return json.dumps(response.model_dump(mode="json"), ensure_ascii=False)

        # Validate the created job in database and return structured response
        return _validate_job_in_database(job_row, job_type, repo)

    except ToolInputError as e:
        response = CreateJobResponse(
            status_code=400,
            success=False,
            message=f"Error: {str(e)}",
            validated=False
        )
        return json.dumps(response.model_dump(mode="json"), ensure_ascii=False)
    except ValueError as e:
        response = CreateJobResponse(
            status_code=400,
            success=False,
            message=f"Validation error: {str(e)}",
            validated=False
        )
        return json.dumps(response.model_dump(mode="json"), ensure_ascii=False)
    except Exception as e:
        error_msg = f"Unexpected error creating job: {str(e)}"
        print(f"[ERROR][create_job_tool] {error_msg}")
        response = CreateJobResponse(
            status_code=500,
            success=False,
            message=error_msg,
            validated=False
        )
        return json.dumps(response.model_dump(mode="json"), ensure_ascii=False)
