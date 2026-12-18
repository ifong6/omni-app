from pydantic import BaseModel
from util_services.llm_wrapper import invoke_llm, workflow_model
from util_services.prompt_registry import find_job_type, get_prompt, job_type_ids, render_job_type_rules

# Job types and their keywords come from omni-staged.yaml -> job_types.

class JobInfoOutputStructure(BaseModel):
    job_type: str
    company_name: str
    job_title: str
    status: str
    message: str

# Prompt text moved to backend/config/omni-staged.yaml -> prompts.finance.extract_job_info

def extract_job_info_list_tool(user_input: str):
    prompt = get_prompt(
        "finance.extract_job_info",
        user_input=user_input,
        job_type_rules=render_job_type_rules("        "),
        job_type_ids=", ".join(job_type_ids()),
    )

    job_info_list = invoke_llm(prompt, JobInfoOutputStructure, llm_model=workflow_model())
    jt = find_job_type(job_info_list.job_type)
    if jt:
        job_info_list.job_type = jt.id   # normalise "design" / "JCP" -> "DESIGN"
    
    print(f"[DEBUG] Job info list: {job_info_list.job_type}")
    print(f"[DEBUG] Job info list: {job_info_list.company_name}")
    print(f"[DEBUG] Job info list: {job_info_list.job_title}")
    print(f"[DEBUG] Job info list: {job_info_list.status}")
    print(f"[DEBUG] Job info list: {job_info_list.message}")
    
    return job_info_list
    