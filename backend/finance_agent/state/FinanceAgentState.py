from typing import Annotated, Optional, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages

class FinanceAgentState(TypedDict, total=False):
    # User context (input only)
    user_input: str
    session_id: Optional[str]  # for live progress steps (util_services.progress)
    agent_type: Optional[str]
    # Active page context from the frontend (active_quo_no / active_job_no) so
    # handlers can act on the quotation/job the user is viewing.
    active_context: Optional[dict]

    # Planning/routing fields (ephemeral workflow state)
    intents: Optional[list[str]]
    # Ids the classifier returned that have no workflow in omni-staged.yaml
    # (e.g. "job:list"); when nothing else is supported the flow replies with the fallback.
    unsupported_intents: Optional[list[str]]
    # Shared conversation window (same one the orchestrator reads), prompt-ready text.
    conversation_history: Optional[str]
    # Entities this conversation is working on, one list per type, most recent
    # first: {"jobs": [...], "quotations": [...], "invoices": [...], "receipts": [...]}.
    # Loaded per request from util_services/entity_memory.py.
    finance_entities: Optional[dict]
    next_handlers: Optional[list[str]]
    index: int

    # Template field resolution
    template_fields: Optional[dict]

    # Extraction & validation
    extracted_info: Optional[dict]
    missing_fields: Optional[list[str]]
    optional_missing_fields: Optional[list[str]]  # subset of missing_fields that are skippable

    # Template filling result (added for V3 template integration)
    filled_template: Optional[dict]

    # Control flags (workflow coordination)
    human_clarification_flag: bool
    validation_passed: Optional[bool]
    optional_asked: bool  # optional fields (e.g. customer_address/phone) asked once
    unit_asked: int       # times we asked for missing line-item units (max 2)

    # Invoice "all vs specific line items" confirmation (human-in-the-loop)
    awaiting_invoice_scope: bool     # interrupted to confirm scope; parse reply on resume
    invoice_scope_confirmed: bool    # user has confirmed which items to invoice
    awaiting_delete_confirm: bool    # interrupted to confirm a quotation delete; parse reply on resume
    delete_confirmed: Optional[bool] # the user's answer (None = not asked yet)

    # Quotation "which job?" disambiguation when a client/project maps to several
    # jobs (human-in-the-loop). Mirrors the invoice-scope handshake.
    awaiting_job_choice: bool        # interrupted to pick a job; parse reply on resume
    job_choice_confirmed: bool       # user has picked the job (or it was unambiguous)
    job_candidates: Optional[list]   # candidate jobs shown, parsed against on resume
    # quotation:copy — a new job + quotation copied from an earlier quotation
    # (human-in-the-loop: pick the source, then confirm the edited draft).
    copy_source_quo_no: Optional[str]      # the quotation being copied, once known
    copy_source_candidates: Optional[list] # quotations listed for the user to pick from
    awaiting_copy_source: bool             # interrupted to pick the source; parse reply on resume
    copy_contact_asked: bool               # new client's address/phone asked once (skippable)
    copy_draft: Optional[dict]             # the edited copy shown for confirmation (CopyDraft)
    awaiting_copy_confirm: bool            # interrupted to confirm the draft; parse reply on resume
    copy_confirmed: Optional[bool]         # True = create it, False = cancelled, None = not decided
    # When set, the clarifier interrupts with this exact message instead of an
    # LLM-composed missing-fields question.
    clarification_override: Optional[str]

    # Response fields (final output only)
    quotation_response: Optional[dict]
    handler_result: Optional[dict]
    finance_flow_output: Optional[str]
    # Structured next pipeline step offered to the user (e.g. draft a quotation
    # for a job just created). Bubbles up to the orchestrator's pending_next_step.
    pending_next_step: Optional[dict]
    # Rendered document for UI preview ({id, name, doc_type, jsx_code, data})
    attached_document: Optional[dict]
    # report:query — table / chart block for the app (report_engine.compute()['block']).
    report: Optional[dict]

    # This request so far, for the info extractor: the user's request, then each
    # follow-up question (with the fields it asked for) and the user's answer.
    # Reset per request in finance_agent_flow; appended by the clarifier.
    request_transcript: Optional[list[str]]

    # Messages (LangGraph communication)
    messages: Annotated[list[AnyMessage], add_messages]
