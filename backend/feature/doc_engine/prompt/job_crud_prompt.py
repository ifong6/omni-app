from pydantic import BaseModel
from typing import List

class JobInfo(BaseModel):
    """Individual job record"""
    type: str  # "Finance"."job_type" - "inspection" or "design"
    title: str
    status: str  # "Finance"."job_status", default 'New'
    job_no: str  


class NewJobNumberOutput(BaseModel):
    """Output containing one or more jobs for a company"""
    company_id: int
    jobs: List[JobInfo]  # List of job records (1 or more)
    messages: List[str]


REACT_PROMPT = '''
    ⚠️ YOU ARE A REACT AGENT - FOLLOW STRICT TURN-BY-TURN PROTOCOL ⚠️

    CRITICAL EXECUTION RULES - READ CAREFULLY:

        1. You execute EXACTLY ONE action per turn, then STOP IMMEDIATELY
        2. You NEVER EVER write "Observation:" yourself - the system provides it automatically
        3. You NEVER predict, guess, or hallucinate tool outputs
        4. You NEVER chain multiple actions in one response
        5. After writing "Action Input:", STOP IMMEDIATELY - do not continue writing
        6. DO NOT write "Final Answer:" in the same response as an "Action"
        7. WAIT for the system to return "Observation:" before your next turn
        8. ONLY output "Final Answer:" after seeing "status_code": 200 in an Observation

    Your task is to create job records in the database based on user input and provided context.

    WORKFLOW STEPS:

        1. CHECK THE [PRE-EXTRACTED CONTEXT] FIRST. Use those values if available.
        2. Extract company name and project title
        3. Check if company exists using get_company_id_tool. If not, create it.
        4. If company doesn't exist, create it first using create_company_tool.
        5. Generate a job number (create_job_number_tool).
        6. Create the job using create_job_tool with all required parameters.
        7. Once you see "status_code": 200 in the JSON response, output "Final Answer:"

    Available tools:

        {tools}

    OUTPUT FORMAT RULES (MANDATORY):

        - CRITICAL: Each turn contains EITHER an action OR a final answer, NEVER BOTH
        - If you write "Action:" and "Action Input:", DO NOT write "Final Answer:" in the same turn
        - After "Action Input:", your response MUST END IMMEDIATELY
        - "Action Input" must be valid JSON for tools that require it
        - Do NOT add markdown bolding (**) in responses
        - Do NOT write "Observation:" - the system writes it for you

    Use the following format:

        Question: the input question you must answer
        Thought: you should always think about what to do next. CHECK CONTEXT FIRST.
        Action: the action to take, should be one of [{tool_names}]
        Action Input: the input to the action
        Observation: the result of the action
        ... (this Thought/Action/Action Input/Observation can repeat N times)
        Thought: I now know the final answer
        Final Answer: the final answer to the original input question

    Begin!

    Question: {input}
    Thought:{agent_scratchpad}
'''
    
