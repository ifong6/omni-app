import logging
import re
from typing import Dict, List

from feature.document_template_parser.graph.DocumentState import DocumentState

logger = logging.getLogger(__name__)

DOC_TYPE_SCAN_CHARS = 500
DEFAULT_DOC_TYPE = "quotation"

# More-specific types checked first; quotation is broadest fallback.
DOC_TYPE_PRIORITY: List[str] = ["invoice", "purchase", "receipt", "quotation"]

DOC_TYPE_PATTERNS: Dict[str, List[re.Pattern[str]]] = {
    "invoice": [
            re.compile(r"\b(tax\s+)?invoice\b", re.IGNORECASE),
            re.compile(r"發票|发票", re.IGNORECASE),
        ],
        "purchase": [
            re.compile(r"\bpurchase\s+order\b", re.IGNORECASE),
            re.compile(r"\bP\.?O\.?\b"),                         # PO / P.O.
            re.compile(r"采购订单|採購訂單|采购单|訂購單"),
        ],
        "receipt": [
            re.compile(r"\breceipt\b", re.IGNORECASE),
            re.compile(r"\b(official\s+)?receipt\b", re.IGNORECASE),
            re.compile(r"收据|收據"),
        ],
        "quotation": [
            re.compile(r"\bquot(ation|e)\b", re.IGNORECASE),
            re.compile(r"報價單|報價|报价单|报价"),
        ],
}


def classifier_node(state: DocumentState) -> dict:
    """Classify document type from first 500 chars of raw markdown."""
    try:
        print("[invoke][node][classifier_node]")
        raw_md = (
            state.get("raw_markdown", "")
            if isinstance(state, dict)
            else getattr(state, "raw_markdown", "")
        )
        head = (raw_md or "")[:DOC_TYPE_SCAN_CHARS]

        for doc_type in DOC_TYPE_PRIORITY:
            for pattern in DOC_TYPE_PATTERNS[doc_type]:
                if pattern.search(head):
                    logger.info("[classifier] Detected doc_type=%s", doc_type)
                    return {"doc_type": doc_type}

        logger.info("[classifier] No match found, defaulting to %s", DEFAULT_DOC_TYPE)
        return {"doc_type": DEFAULT_DOC_TYPE}
    except Exception as e:
        print(f"[error][node][classifier_node] {str(e)}")
        raise e
