from ..config.MainFlowState import MainFlowState
from ..utils.language import get_language_instruction


def finance_task_options_node(state: MainFlowState):

    print("[MAIN FLOW_INVOKE][finance_task_options_node]")

    user_input = getattr(state, "user_input", "")

    messages = """
        **财务模块选项：**
        (请选择您需要的服务)

        1️⃣ **工程Job管理** - 创建、查询、更新工程订单
        2️⃣ **报价单** - 生成和管理报价单
        3️⃣ **发票** - 发票开具和查询
        4️⃣ **收据** - 收据管理
        5️⃣ **收支统计** - 查看收入和支出报表
        6️⃣ **流水号查询** - 查询银行流水
        7️⃣ **月结单** - 生成月度结算单
        8️⃣ **银行账本** - 查看公司银行账本

        请输入您需要的服务编号或名称，或者直接描述您的需求。

        **Finance Module Options:**
        (Please select the service you need)

        1️⃣ **Engineering Job Management** - Create, query, update **JOB** orders / **WORK** orders
        2️⃣ **Quotations** - Generate and manage quotations
        3️⃣ **Invoices** - Issue and query invoices
        4️⃣ **Receipts** - Receipt management
        5️⃣ **Revenue/Expense Reports** - View income and expense reports
        6️⃣ **Bank Statement Query** - Query bank transactions
        7️⃣ **Monthly Statement** - Generate monthly settlement
        8️⃣ **Bank Ledger** - View company bank ledger

        Please enter the service number or name, or directly describe your needs."""

    return {
        "final_response": {
            "status": "show_finance_options",
            "messages": messages,
        }
    }
