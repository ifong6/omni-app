from langchain_core.tools import Tool

from finance_agent.domains.invoice.tools.create_invoice_no_tool import create_invoice_no_tool
from finance_agent.domains.invoice.tools.create_invoice_in_db import create_invoice_in_db
from finance_agent.domains.invoice.tools.fill_and_render_invoice_tool import fill_and_render_invoice_tool
from finance_agent.domains.invoice.tools.update_invoice_due_date import update_invoice_due_date
from finance_agent.domains.quotation.quotation_crud_tools import history_look_up_tool

# Invoice creation calls exactly these three tools, in order:
#   1. create_invoice_no_tool     (from the source quotation/job number)
#   2. create_invoice_in_db       (items come from the [PRE-EXTRACTED CONTEXT])
#   3. fill_and_render_invoice_tool
# history_look_up is only needed when the context lacks the source quotation.
invoice_crud_tools = [
    Tool(
        name="history_look_up",
        func=history_look_up_tool,
        description="""Look up a client's LATEST quotation (or a specific one) and get its saved
        line items + client info. Input: a plain string — client/company name, quotation number,
        or job number. Output: {quo_no, client_name, client_address, client_phone, project_name, items}.
        ONLY needed if the [PRE-EXTRACTED CONTEXT] does not already contain the items/client info."""
    ),
    Tool(
        name="create_invoice_no_tool",
        func=create_invoice_no_tool,
        description="""STEP 1: Generate the next invoice number from the source quotation or job number.
        Input: quotation number (e.g. "Q-JCP-26-02-1") or job number (e.g. "JCP-26-02-1") as a plain string.
        Output: {"invoice_no": "INV-JCP-26-02-1"}"""
    ),
    Tool(
        name="create_invoice_in_db",
        func=create_invoice_in_db,
        description="""STEP 2: Save the invoice to the database (one row per line item).
        Input JSON: {"invoice_no": <from step 1>, "quotation_no": <source quote if known>,
        "items": <the line items from [PRE-EXTRACTED CONTEXT] — use them EXACTLY as given>,
        "client_name": ..., "client_address": ..., "project_name": ...,
        "due_date"/"due_days": the payment deadline ONLY if the user gave one (from [PRE-EXTRACTED CONTEXT])}.
        Missing client/project/currency fields are auto-filled from the source quotation.
        Output: {"success": true, "invoice_no": ..., "items_inserted": n, "total_amount": ..., "due_date": ...,
        "payment_terms": <one sentence — include it in your final answer>}"""
    ),
    Tool(
        name="fill_and_render_invoice_tool",
        func=fill_and_render_invoice_tool,
        description="""STEP 3 (FINAL): Fill the client's invoice template and render it for the UI.
        Input: the invoice number string from step 1 (e.g. "INV-JCP-26-02-1").
        Call this LAST, right after create_invoice_in_db succeeds — then give your final answer
        confirming the invoice number."""
    ),
    Tool(
        name="update_invoice_due_date",
        func=update_invoice_due_date,
        description="""Change WHEN the client must pay an existing invoice (e.g. the user replies "改為 60 日" /
        "1月31日到期" after Omni stated the default deadline). Input JSON: {"invoice_no": "INV-...",
        "due_date": "YYYY-MM-DD"} or {"invoice_no": "INV-...", "due_days": 60} (days from the invoice date).
        Output: {"success": true, "due_date": ..., "payment_terms": <sentence — include it in your answer>}"""
    ),
]
