import re
import logging
from typing import Dict, List
from app.graph.state import DocumentState

logger = logging.getLogger(__name__)

DOC_TYPE_SCAN_CHARS = 600
DEFAULT_DOC_TYPE = "quotation"

# More-specific types checked first; quotation is the broadest fallback.
DOC_TYPE_PRIORITY: List[str] = ["invoice", "purchase", "receipt", "quotation"]

DOC_TYPE_PATTERNS: Dict[str, List[re.Pattern]] = {
    "invoice": [
        re.compile(r"\b(tax\s+)?invoice\b", re.IGNORECASE),
        re.compile(r"發票|发票"),
    ],
    "purchase": [
        re.compile(r"\bpurchase\s+order\b", re.IGNORECASE),
        re.compile(r"\bP\.?O\.?\b"),
        re.compile(r"采购订单|採購訂單|采购单|訂購單"),
    ],
    "receipt": [
        re.compile(r"\b(official\s+)?receipt\b", re.IGNORECASE),
        re.compile(r"收据|收據"),
    ],
    "quotation": [
        re.compile(r"\bquot(ation|e)\b", re.IGNORECASE),
        re.compile(r"報價單|報價|报价单|报价"),
    ],
}


def classifier_node(state: DocumentState) -> dict:
    """Determine document type by scanning the first portion of raw markdown."""
    raw_md = state.get("raw_markdown", "")
    head = raw_md[:DOC_TYPE_SCAN_CHARS]

    for doc_type in DOC_TYPE_PRIORITY:
        for pattern in DOC_TYPE_PATTERNS[doc_type]:
            if pattern.search(head):
                logger.info(f"[classifier] Detected doc_type={doc_type}")
                return {"doc_type": doc_type}

    logger.info(f"[classifier] No match found, defaulting to {DEFAULT_DOC_TYPE}")
    return {"doc_type": DEFAULT_DOC_TYPE}
