from ..config.MainFlowState import MainFlowState
from ..utils.language import get_language_instruction


def hr_task_options_node(state: MainFlowState):

    print("[MAIN FLOW_INVOKE][hr_task_options_node]")

    user_input = getattr(state, "user_input", "")

    messages = """
        **人事模块选项：**
        (请选择您需要的服务)

        1️⃣ **员工管理** - 员工信息录入、查询、更新
        2️⃣ **考勤管理** - 考勤记录、请假、加班管理
        3️⃣ **薪资管理** - 工资发放、薪资查询
        4️⃣ **招聘管理** - 职位发布、候选人管理
        5️⃣ **培训管理** - 培训计划、培训记录
        6️⃣ **绩效管理** - 绩效考核、评估

        请输入您需要的服务编号或名称，或者直接描述您的需求。

        **HR Module Options:**
        (Please select the service you need)

        1️⃣ **Employee Management** - Employee information entry, query, update
        2️⃣ **Attendance Management** - Attendance records, leave, overtime management
        3️⃣ **Payroll Management** - Salary payment, payroll query
        4️⃣ **Recruitment Management** - Job posting, candidate management
        5️⃣ **Training Management** - Training plans, training records
        6️⃣ **Performance Management** - Performance appraisal, evaluation

        Please enter the service number or name, or directly describe your needs.
    """

    return {
        "final_response": {
            "status": "show_hr_options",
            "messages": messages,
        }
    }
