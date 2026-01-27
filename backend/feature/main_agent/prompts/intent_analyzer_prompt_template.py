from pathlib import Path
from pydantic import BaseModel

class IntentClassifierOutput(BaseModel):
    intents: list[str]
    messages: str

INTENT_ANALYZER_PROMPT_TEMPLATE = """
    You will be provided with users' queries. Classify each query into one 
    or multiple intents by analyzing the queries.

    Step 1: Read User input:
    
        {user_input}
    
    Step 2: Categorize user request into one or more available intents :
    - "FINANCE_TASK_OPTIONS" - Use when user asks what finance tasks are available or what you can do for finance
    - "HR_TASK_OPTIONS" - Use when user asks what HR tasks are available or what you can do for HR
    - "CALL_FINANCE_AGENT" - Use when user wants to perform a specific finance task:
        1️⃣ **Engineering Job Management** - Create, query, update **JOB** orders / **WORK** orders
        2️⃣ **Quotations** - Generate and manage quotations
        3️⃣ **Invoices** - Issue and query invoices
        4️⃣ **Receipts** - Receipt management
        5️⃣ **Revenue/Expense Reports** - View income and expense reports
        6️⃣ **Bank Statement Query** - Query bank transactions
        7️⃣ **Monthly Statement** - Generate monthly settlement
        8️⃣ **Bank Ledger** - View company bank ledger
        
    - "CALL_HR_AGENT" - Use when user wants to perform a specific HR task:
        1️⃣ **Employee Management** - Employee information entry, query, update
        2️⃣ **Attendance Management** - Attendance records, leave, overtime management
        3️⃣ **Payroll Management** - Salary payment, payroll query
        4️⃣ **Recruitment Management** - Job posting, candidate management
        5️⃣ **Training Management** - Training plans, training records
        6️⃣ **Performance Management** - Performance appraisal, evaluation
        
    - "UNCLEAR" - Use only when the user's intent cannot be determined or doesn't fit any category

    Step 3: **MUST** use **IntentClassifierOutput** for output schema.
    ```json
    {{
        "intents": ["<your inference result of user intent(s) per step 2],
        "messages": "<brief confirmation message or feedback message per your intent inference result>"
    }}
    ```
"""
