from langchain_core.tools import Tool

from finance_agent.domains.job_list.tools.create_job_number_tool import create_job_number_tool
from finance_agent.domains.job_list.tools.create_job_tool import create_job_tool
from finance_agent.domains.job_list.tools.extract_job_info_list_tool import extract_job_info_list_tool
from finance_agent.domains.job_list.tools.update_job_tool import update_job_tool
from util_services.prompt_registry import job_types

_TYPES = " or ".join(f"'{t.id}'" for t in job_types().types)
_EXAMPLE = job_types().types[0].id if job_types().types else "DESIGN"

job_crud_tools = [
    Tool(
        name="create_job_tool",
        func=create_job_tool,
        description=(
            "Create a new job in the local job store. Required parameters: "
            f"job_type ({_TYPES}), job_title (string), "
            "client (client/company name as plain string), "
            "job_no (job number string like 'JCP-25-01-1', optional), "
            "due_date (deadline as YYYY-MM-DD, optional — only when the user gives one, e.g. 12月20日交 / due Dec 20)."
        ),
    ),
    Tool(
        name="extract_job_info_list_tool",
        func=extract_job_info_list_tool,
        description="Extract the job info from the user input and return a list of job info.",
    ),
    Tool(
        name="create_job_number_tool",
        func=create_job_number_tool,
        description=(
            "Generate job number(s) for new project(s). Input: JSON list of job objects "
            f"with 'job_type' ({_TYPES}) and 'job_title'. Example: [{{\"job_type\": \"{_EXAMPLE}\", "
            "\"job_title\": \"A1項目施工方案計算\"}]. Returns the generated job numbers (the type's "
            "prefix + year + next sequence + item). IMPORTANT: This tool ONLY generates job numbers, it does "
            "NOT save the job. After getting job numbers, you MUST call create_job_tool "
            "to actually save the job."
        ),
    ),
    Tool(
        name="update_job_tool",
        func=update_job_tool,
        description=(
            "Update a job's fields. Locate the job by job_no (preferred) or title. "
            "Optional fields to update: new_title, job_no, status, quotation_status, "
            "quotation_issued_at (use 'current' or 'now' for the current timestamp), "
            "client, due_date (YYYY-MM-DD deadline). Setting status COMPLETED records the completion date."
        ),
    ),
]
