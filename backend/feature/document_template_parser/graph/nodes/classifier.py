import logging
import re
from typing import Dict, List, Optional

from shared.constants import DEFAULT_DOC_TYPE, DOC_TYPE_SCAN_CHARS

logger = logging.getLogger(__name__)

# More-specific types checked first; fallback is DEFAULT_DOC_TYPE ("others").
DOC_TYPE_PRIORITY: List[str] = ["invoice", "purchase", "receipt", "quotation"]

DOC_TYPE_PATTERNS: Dict[str, List[re.Pattern[str]]] = {
    "invoice": [
            re.compile(r"\b(tax\s+)?invoice\b", re.IGNORECASE),
            re.compile(r"\bdebit\s+note\b", re.IGNORECASE),
            re.compile(r"\bbill\b", re.IGNORECASE),
            re.compile(r"發票|发票|帳單|账单|賬單"),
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


def classify_doc_type(text: str, scan_chars: Optional[int] = None) -> str:
    """Pure function: classify document type from raw text.

    Args:
        text: Raw extracted text (markdown) to scan for doc-type keywords.
        scan_chars: How many leading chars to scan. When None, uses
            DOC_TYPE_SCAN_CHARS. Pass len(text) to scan the full content
            (useful for small XLSX files where the keyword may appear late).

    Returns one of the known doc types or DEFAULT_DOC_TYPE ("others") as fallback.
    """
    limit = scan_chars if scan_chars is not None else DOC_TYPE_SCAN_CHARS
    head = (text or "")[:limit]

    for doc_type in DOC_TYPE_PRIORITY:
        for pattern in DOC_TYPE_PATTERNS[doc_type]:
            if pattern.search(head):
                logger.info("[classifier] Detected doc_type=%s", doc_type)
                return doc_type

    logger.info("[classifier] No match found, defaulting to %s", DEFAULT_DOC_TYPE)
    return DEFAULT_DOC_TYPE


