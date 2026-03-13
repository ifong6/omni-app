from typing import List

# ============================================================================
# INTENT → DOC TYPE MAPPING (for template-driven fields)
# ============================================================================

INTENT_DOC_TYPE_MAP = {
    "quotation:create": "quotation",
    "invoice:create": "invoice",
    "receipt:create": "receipt",
}

# ============================================================================
# INTENT → REQUIRED FIELDS MAPPING (fallback for non-template intents)
# ============================================================================

INTENT_REQUIRED_FIELDS = {
    # Job Management Operations
    "job:create": ["company_name", "job_items"],
    "job:update": ["job_no", "update_fields"],
    "job:delete": ["job_no"],

    # Quotation Management Operations
    "quotation:create": ["job_no", "quotation_items"],
    "quotation:update": ["quotation_no", "update_fields"],
    "quotation:delete": ["quotation_no"],

    # Invoice Management Operations
    "invoice:create": ["reference_no"],
    "invoice:update": ["invoice_no", "update_fields"],

    # Receipt Management Operations
    "receipt:create": ["client_name", "receipt_amount", "payment_method", "reference_no", "payment_date"],

    # Bankbook Operations
    "bankbook:verify": ["transaction_date", "transaction_amount"],
}


# ============================================================================
# FIELD EXTRACTION INSTRUCTIONS (For LLM)
# ============================================================================

FIELD_EXTRACTION_INSTRUCTIONS = {
    # Job fields
    "company_name": (
        "The full name of the company or client. "
        "Examples: 'XX(澳門)工程有限公司', 'XX工程及管理顧問公司', 'XX建築工程有限公司', 'XXX建築置業有限公司'. "
        "Valid names often contain terms like 'Engineering (工程)', 'Construction (建築)', 'Consultancy (顧問)', or locations in brackets like '(澳門)'."
    ),
    "job_items": (
        "The specific technical title of the project, calculation, engineering task, or service type. "
        "Examples: "
        "'ELS Modelling (理正深基坑) for Lot B1', "
        "'Sky Car Rope replacement - Scaffold design calculation', "
        "'Testing (檢測)', "
        "'Consultancy Services (顧問服務)', "
        "'Project Supervision Services (工程監理服務)'. "
        "CRITICAL: Do NOT extract generic intent phrases like 'new job', 'job order', 'create project'. "
        "If no specific technical title or service is provided, leave this field empty."
    ),

    "job_no": "The job number (e.g., JCP-25-01 or JICP-25-01)",

    # Quotation fields
    "quotation_items": "List of quotation items, each with: description, quantity (optional, defaults to 1), and subtotal. Total will be calculated automatically.",
    "quotation_no": "The quotation number (e.g., Q-JCP-25-01-1 or Q-JICP-25-01-1)",

    # Invoice fields
    "reference_no": "The quotation number and/or job number to create invoice for",
    "invoice_no": "The invoice number",

    # Receipt fields
    "client_name": "The client or customer name who made the payment",
    "receipt_amount": "The amount received from customer",
    "payment_method": "Payment method: 'check' if customer paid by check (支票), 'bank_transfer' if customer transferred money (過賬/轉賬)",
    "payment_date": "The date when payment was received from customer",
    "check_number": "Check number - ONLY extract if payment_method is 'check'. Otherwise return null.",

    # Bankbook fields
    "transaction_date": "The date of the bank transaction",
    "transaction_amount": "The amount of the transaction",

    # Generic fields for update operations
    "update_fields": "The fields and their new values that need to be updated",
}


# ============================================================================
# FIELD DISPLAY NAMES (User-Facing)
# ============================================================================

FIELD_DISPLAY_NAMES = {
    # Job fields
    "company_name": "Company/Client name",
    "job_items": "Job details (one or more jobs for this company)",
    "job_no": "Job number",

    # Quotation fields
    "quotation_items": "Quotation items (description, qty, subtotal)",
    "quotation_no": "Quotation number",

    # Invoice fields
    "reference_no": "Quotation number and/or Job number",
    "invoice_no": "Invoice number",

    # Receipt fields
    "client_name": "Client name",
    "receipt_amount": "Receipt amount",
    "payment_method": "Payment method (check/bank transfer)",
    "payment_date": "Payment received date",
    "check_number": "Check number (if paid by check)",

    # Bankbook fields
    "transaction_date": "Transaction date",
    "transaction_amount": "Transaction amount",

    # Generic fields
    "update_fields": "Fields to update",
}


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def get_required_fields_for_intents(intents: list[str]) -> list[str]:
    all_fields = set()
    for intent in intents:
        fields = INTENT_REQUIRED_FIELDS.get(intent, [])
        all_fields.update(fields)
    return list(all_fields)


def get_field_display_name(field_key: str) -> str:
    return FIELD_DISPLAY_NAMES.get(field_key, field_key)


def get_field_extraction_instruction(field_key: str) -> str:
    return FIELD_EXTRACTION_INSTRUCTIONS.get(field_key, field_key)


def validate_field_coverage() -> dict:
    all_referenced_fields = set()
    for fields in INTENT_REQUIRED_FIELDS.values():
        all_referenced_fields.update(fields)

    missing_instructions = [
        f for f in all_referenced_fields
        if f not in FIELD_EXTRACTION_INSTRUCTIONS
    ]

    missing_display_names = [
        f for f in all_referenced_fields
        if f not in FIELD_DISPLAY_NAMES
    ]

    return {
        "valid": len(missing_instructions) == 0 and len(missing_display_names) == 0,
        "missing_instructions": missing_instructions,
        "missing_display_names": missing_display_names,
    }


_validation_result = validate_field_coverage()
if not _validation_result["valid"]:
    import warnings
    warning_msg = "Intent field mapping configuration is incomplete:\n"
    if _validation_result["missing_instructions"]:
        warning_msg += f"  Missing extraction instructions: {_validation_result['missing_instructions']}\n"
    if _validation_result["missing_display_names"]:
        warning_msg += f"  Missing display names: {_validation_result['missing_display_names']}\n"
    warnings.warn(warning_msg, UserWarning)
