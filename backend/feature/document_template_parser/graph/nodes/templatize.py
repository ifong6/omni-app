from typing import Dict, Any

from ..DocumentState import DocumentState
from ...services.templatize_service import run_templatize
from ...config.settings import settings


async def react_templatize(state: DocumentState) -> Dict[str, Any]:
    """
    Step 7: Convert hardcoded JSX into a reusable template with semantic
    component architecture, dynamic table widths, pre-wrap typography,
    and interactive signature canvases.
    """
    job_dir = settings.STORAGE_ROOT / state["job_id"]

    result = run_templatize(
        merged_jsx=state.get("merged_jsx", ""),
        parsed_data=state.get("normalized_data", {}),
        output_dir=job_dir,
        validation_report=state.get("validation_report", {}),
    )

    return {
        "template_jsx": result.template_jsx,
        "props_schema": result.props_schema,
    }
