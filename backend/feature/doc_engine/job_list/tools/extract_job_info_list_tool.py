from pydantic import BaseModel
from app.llm.invoke_openai_llm import invoke_openai_llm

class JobInfoOutputStructure(BaseModel):
    job_type: str
    company_name: str
    job_title: str
    status: str
    message: str

extract_job_info_prompt = """
    You are extracting job information from user input.

    Step 1: Read the user input: 
        ```text
        {user_input}
        ```

    Step 2: Follow the following instructions:
        1. Extract the EXACT company name from the input (preserve Chinese characters exactly)
        2. Extract the EXACT project/job title from the input (preserve Chinese characters exactly)
        3. Determine job_type based on the project description:
            - Lable "INSPECTION" if the project involves: 檢測, 檢查, inspection, checking, testing, assessment, audit, examination, verification
            - Lable Use "DESIGN" if the project involves: 設計, 建造, 施工, design, construction, build, development, installation
        4. Set status to "NEW"
        

    Step 3: MUST output the following information using **JobInfoOutputStructure** schema:
        ```json
        {{
            "job_type": "<inferred job type or 'unknown' if not provided, DO NOT hallucinate or make up job type.>",
            "company_name": "<exact company name or 'unknown' if not provided, DO NOT hallucinate or make up company names.>",
            "job_title": "<exact project/job title or 'unknown' if not provided, DO NOT hallucinate or make up job title.>",
            "status": "<inferred status or 'unknown' if not provided>",
            "message": "<inferred message from the tool execution or provide error message if failed>"
        }}
        ```
"""

def extract_job_info_list_tool(user_input: str):
    prompt = extract_job_info_prompt.format(user_input=user_input)
    
    job_info_list = invoke_openai_llm(prompt, config=JobInfoOutputStructure)
    
    print(f"[DEBUG] Job info list: {job_info_list.job_type}")
    print(f"[DEBUG] Job info list: {job_info_list.company_name}")
    print(f"[DEBUG] Job info list: {job_info_list.job_title}")
    print(f"[DEBUG] Job info list: {job_info_list.status}")
    print(f"[DEBUG] Job info list: {job_info_list.message}")
    
    return job_info_list
    