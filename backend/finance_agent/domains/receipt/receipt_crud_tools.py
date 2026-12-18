from langchain_core.tools import Tool

from finance_agent.domains.receipt.tools.create_receipt_no_tool import create_receipt_no_tool
from finance_agent.domains.receipt.tools.create_receipt_in_db import create_receipt_in_db
from finance_agent.domains.receipt.tools.fill_and_render_receipt_tool import fill_and_render_receipt_tool

# Receipt creation calls exactly these three tools, in order:
#   1. create_receipt_no_tool     (from the referenced invoice/quotation/job number)
#   2. create_receipt_in_db       (data comes from the [PRE-EXTRACTED CONTEXT])
#   3. fill_and_render_receipt_tool
receipt_crud_tools = [
    Tool(
        name="create_receipt_no_tool",
        func=create_receipt_no_tool,
        description="""STEP 1: Generate the next receipt number from the referenced invoice
        (or quotation / job) number. Input: e.g. "INV-JCP-26-02-1" as a plain string.
        Output: {"receipt_no": "REC-JCP-26-02-1"}"""
    ),
    Tool(
        name="create_receipt_in_db",
        func=create_receipt_in_db,
        description="""STEP 2: Save the receipt to the database.
        Input JSON: {"receipt_no": <from step 1>, "received_from": ..., "amount_mop": ...,
        "invoice_number": <the invoice being paid>, "payment_for": ..., "project_name": ...,
        "amount_chinese": ..., "date": ...} — take these from the [PRE-EXTRACTED CONTEXT]
        EXACTLY as given (they are already resolved from the client's latest invoice). Leave
        bank_name/check_number blank; the user fills those on the receipt. amount_chinese is
        auto-derived if omitted.
        Output: {"success": true, "receipt_no": ..., "amount_mop": ...}"""
    ),
    Tool(
        name="fill_and_render_receipt_tool",
        func=fill_and_render_receipt_tool,
        description="""STEP 3 (FINAL): Fill the receipt template and render it for the UI.
        Input: the receipt number string from step 1 (e.g. "REC-JCP-26-02-1").
        Call this LAST, right after create_receipt_in_db succeeds — then give your final
        answer confirming the receipt number."""
    ),
]
