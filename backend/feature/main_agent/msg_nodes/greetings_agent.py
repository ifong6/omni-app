from ..config.MainFlowState import MainFlowState
from ..utils.language import get_language_instruction


def greetings_agent_node(state: MainFlowState):
    """
    Greetings agent node.
    Handles user greetings (Hello, Hi, 你好, etc.)
    """
    print("[MAIN FLOW_INVOKE][greetings_agent_node]")

    user_input = getattr(state, "user_input", "")

    # Detect language for appropriate greeting response
    language_instruction = get_language_instruction(user_input)

    # Determine if we should respond in Chinese or English
    is_chinese = any(char in user_input for char in "你好您嗨")

    if is_chinese:
        messages = """您好！我是公司物流助手。我可以帮您处理以下业务：

**财务相关 (Finance)：**
- 工程Job管理 / 报价单 / 发票 / 收据
- 收支统计 / 流水号查询 / 月结单 / 银行账本

**人事相关 (HR)：**
- 员工管理 / 考勤 / 薪资

请告诉我您需要什么帮助？"""
    else:
        messages = """Hello! I'm your company logistics assistant. I can help you with:

**Finance:**
- Engineering Job Management / Quotations / Invoices / Receipts
- Revenue/Expense Reports / Bank Statements / Monthly Statements

**HR (Human Resources):**
- Employee Management / Attendance / Payroll

How can I help you today?"""

    return {
        "final_response": {
            "status": "greeting",
            "messages": messages,
        }
    }
