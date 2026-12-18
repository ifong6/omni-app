from copy import deepcopy
from typing import Any, Dict, Optional

from pydantic import BaseModel

from ..state.agent_orchestrator_state import AgentOrchestratorState
from util_services.llm_wrapper import invoke_llm, workflow_model


class Agent1MetadataOutput(BaseModel):
    """
    Parsed output for HTML metadata extraction (AGENT 1).

    The LLM should return a single JSON object in this schema.
    """

    doc_type: Optional[str] = None
    language: Optional[list[str]] = None
    customer: Optional[Dict[str, Any]] = None
    project: Optional[Dict[str, Any]] = None
    currency: Optional[str] = None
    line_items: Optional[list[Dict[str, Any]]] = None
    totals: Optional[Dict[str, Any]] = None
    remarks: Optional[list[str]] = None
    company_contact: Optional[Dict[str, Any]] = None
    evidence: Optional[Dict[str, Any]] = None


class MetadataCritiqueOutput(BaseModel):
    """
    Parsed output for the critique / comparison step (LLM Node 2).
    """

    missing_fields: list[str] = []
    conflicting_fields: Dict[str, Dict[str, Any]] = {}
    format_issues: list[str] = []
    coverage_score: Optional[float] = None
    agreement_score: Optional[float] = None
    final_recommended_metadata: Optional[Dict[str, Any]] = None


def html_metadata_extract_node(state: AgentOrchestratorState) -> dict:
    """
    AGENT 1: HTML metadata extract (Gemini + llama as tool).

    Contract:
    - Reads: document_html
    - Writes: agent1_metadata
    """
    try:
        print("[invoke][node][html_metadata_extract_node]")
        if not state.document_html:
            print("  [WARN] No document_html found on state; skipping extraction.")
            return {}

        system_prompt = (
            "You are AGENT 1 in a document-processing pipeline. "
            "Your task is to extract structured metadata from HTML that was rendered from a PDF. "
            "Return ONLY a JSON object that matches the given schema, with no extra text."
        )

        user_prompt = f"""
Extract the following fields from this quotation-like HTML document.

Rules:
- Do NOT guess; if a field is not explicitly present, set it to null.
- For every non-null field, include evidence:
  - one or more identifiers (e.g., 'block_id' or position hints)
  - and a short exact quote used.
- Make sure the JSON you output is valid and matches the schema.

Target schema (keys):
- doc_type (e.g. "quotation")
- language (list of language codes, e.g. ["zh", "en"])
- customer: object with name, address, phone, email (if present)
- project: object with name
- currency: string (e.g. "MOP")
- line_items: list of rows with index, description, quantity, unit, unit_price, subtotal
- totals: object with subtotal, tax, grand_total (if present)
- remarks: list of strings
- company_contact: object with address, phone, email
- evidence: object mapping field paths (e.g. "customer.name") to a list of evidence entries
           (each evidence entry may contain an identifier and exact quote).

HTML content:
{state.document_html}
"""

        prompt = f"{system_prompt}\n\n{user_prompt}"
        parsed = invoke_llm(prompt, Agent1MetadataOutput, llm_model=workflow_model())
        metadata_dict = parsed.model_dump()
        print("  [DEBUG] Extracted metadata keys:", list(k for k, v in metadata_dict.items() if v is not None))

        return {
            "agent1_metadata": metadata_dict,
        }
    except Exception as e:
        print(f"[error][node][html_metadata_extract_node] {str(e)}")
        return {
            "agent1_metadata": {
                "error": str(e),
            }
        }


def html_metadata_clean_customer_node(state: AgentOrchestratorState) -> dict:
    """
    Step 2: clean customer data.

    Contract:
    - Reads: agent1_metadata
    - Writes: metadata_sanitized

    Anything relating to the customer is cleared or replaced with placeholders,
    while non-personal business metadata is kept.
    """
    try:
        print("[invoke][node][html_metadata_clean_customer_node]")
        if not state.agent1_metadata:
            print("  [WARN] No agent1_metadata found on state; nothing to sanitize.")
            return {}

        sanitized = deepcopy(state.agent1_metadata)

        # Remove or mask customer-related fields at the top level
        for key in ["customer", "customer_name", "customer_address", "customer_email", "customer_phone"]:
            if key in sanitized:
                sanitized[key] = None

        # If 'project' might contain PII, you can choose to mask it instead of dropping.
        project = sanitized.get("project")
        if isinstance(project, dict):
            for field in ["name", "customer_reference"]:
                if field in project:
                    project[field] = "[REDACTED]"
            sanitized["project"] = project

        print("  [DEBUG] Sanitized metadata keys:", list(sanitized.keys()))

        return {
            "metadata_sanitized": sanitized,
        }
    except Exception as e:
        print(f"[error][node][html_metadata_clean_customer_node] {str(e)}")
        return {}


def html_metadata_critique_node(state: AgentOrchestratorState) -> dict:
    """
    LLM Node 2 (Claude-style): read original document and Agent 1 output,
    then compare and critique, including checking whether metadata is complete.

    Contract:
    - Reads: document_html, agent1_metadata
    - Writes: metadata_critique

    Steps:
    1) Independently infer metadata again from the HTML.
    2) Compare that independent view against agent1_metadata.
    3) Produce a critique report (missing fields, conflicts, scores, and an optional merged view).
    """
    try:
        print("[invoke][node][html_metadata_critique_node]")
        if not state.document_html or not state.agent1_metadata:
            print("  [WARN] Missing document_html or agent1_metadata; cannot critique.")
            return {}

        system_prompt = (
            "You are LLM Node 2 in a document-processing pipeline. "
            "You act as an independent reviewer and critic of AGENT 1's metadata extraction."
        )

        user_prompt = f"""
You will:
1) Read the same HTML document that AGENT 1 saw.
2) Read AGENT 1's JSON metadata output.
3) Compare your own understanding of the document with AGENT 1's metadata.

Tasks:
- Identify fields that AGENT 1 appears to have missed (missing_fields).
- Identify fields where your reading disagrees with AGENT 1 (conflicting_fields).
- Note any formatting issues (dates, currency, totals) (format_issues).
- Compute:
  - coverage_score: between 0 and 1, estimating how complete AGENT 1 is.
  - agreement_score: between 0 and 1, how often AGENT 1 matches your reading.
- Optionally propose a final_recommended_metadata object that either:
  - accepts AGENT 1's value,
  - uses your alternative value,
  - or sets the field to null and flags it implicitly when uncertain.

Return ONLY a JSON object that matches the expected schema.

HTML document:
{state.document_html}

AGENT 1 metadata JSON:
{state.agent1_metadata}
"""

        prompt = f"{system_prompt}\n\n{user_prompt}"
        parsed = invoke_llm(prompt, MetadataCritiqueOutput, llm_model=workflow_model())
        critique_dict = parsed.model_dump()
        print("  [DEBUG] Critique keys:", list(critique_dict.keys()))

        return {
            "metadata_critique": critique_dict,
        }
    except Exception as e:
        print(f"[error][node][html_metadata_critique_node] {str(e)}")
        return {
            "metadata_critique": {
                "error": str(e),
            }
        }
