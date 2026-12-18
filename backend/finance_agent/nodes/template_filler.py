"""
Template filler node for finance agent flow.
Fills active template with extracted data after planning phase.
"""
from typing import Dict, Any
import logging
from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.services.template_service_v3 import V3TemplateService

logger = logging.getLogger(__name__)


def _enrich_customer_from_job(extracted_info: Dict[str, Any]) -> None:
    """Fill missing customer_name from the job record (its `client` field).

    Only the client NAME lives on the job; address/phone are provided by the
    user in conversation and arrive via extraction. User-provided values win;
    lookup failures degrade gracefully.
    """
    project_name = extracted_info.get("project_name")
    if not project_name or extracted_info.get("customer_name"):
        return

    try:
        from storage.tinydb_job_store import job_db
        job = job_db.find_by_title(str(project_name).strip())
    except Exception as e:
        logger.warning(f"  [AUTO-FILL] Job lookup failed for '{project_name}': {e}")
        return

    if not job:
        logger.info(f"  [AUTO-FILL] No job found for project '{project_name}'")
        return

    if job.get("client"):
        extracted_info["customer_name"] = job["client"]
        logger.info("  [AUTO-FILL] customer_name from job's client field")


def template_filler_node(state: FinanceAgentState, config) -> Dict[str, Any]:
    """
    Fill active template with extracted data after planning.

    Graceful degradation: If template not found, flow continues normally.
    """
    logger.info("[FINANCE FLOW][template_filler_node] Starting template fill")

    # Skip if not applicable (use dict-style access for TypedDict)
    template_fields = state.get("template_fields")
    doc_type = template_fields.get("doc_type") if template_fields else None
    extracted_info = state.get("extracted_info")

    if not doc_type or not extracted_info:
        logger.info(f"  [SKIP] doc_type={doc_type}, has_data={bool(extracted_info)}")
        return {}

    # Get user_id from config
    user_id = config["configurable"].get("user_id")
    if not user_id:
        logger.warning("  [SKIP] No user_id in config - template filling requires user_id")
        return {}

    # Auto-fill company defaults from learned profile (if available)
    learned_profile = template_fields.get("learned_profile")
    if learned_profile:
        company_defaults = learned_profile.get("company_defaults", {})
        for field_key, default_info in company_defaults.items():
            if field_key not in extracted_info or not extracted_info[field_key]:
                value = default_info.get("value")
                if value:
                    extracted_info[field_key] = value
                    logger.info(f"  [AUTO-FILL] {field_key} from learned profile (confidence={default_info.get('confidence', '?')})")

    # Auto-fill customer details from the job's company record — the customer
    # was already captured at job creation, so the user isn't asked again.
    _enrich_customer_from_job(extracted_info)

    try:
        # Fill template
        service = V3TemplateService()
        result = service.fill_template(
            user_id=user_id,
            doc_type=doc_type,
            data=extracted_info
        )

        if result:
            logger.info(f"  [SUCCESS] Filled template: {result['template_name']}")
            return {"filled_template": result}

        logger.info("  [SKIP] No matching template found")
        return {}  # Graceful degradation - flow continues

    except Exception as e:
        logger.error(f"  [ERROR] Template filling failed: {e}", exc_info=True)
        # Graceful degradation - don't break the flow
        return {}
