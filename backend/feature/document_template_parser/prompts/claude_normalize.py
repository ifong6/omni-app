from typing import Dict, Any


def build_claude_normalize_prompt(parsed_data: Dict[str, Any]) -> str:
    """
    Constructs the prompt for Claude to normalize raw LlamaParse output
    into clean, structured data with OCR corrections and entity mapping.
    """
    raw_text = parsed_data.get("raw_text", "")
    page_count = parsed_data.get("pages", 1)

    return f"""
You are a senior data extraction specialist working on scanned business documents (quotations, invoices, receipts, purchase orders).

Your task is to normalize raw OCR/parsed text into clean, structured data.

## Raw Parsed Text ({page_count} page(s)):
```
{raw_text}
```

## Instructions

### 1. ENTITY NORMALIZATION
- **Dates**: Convert ALL dates to ISO 8601 format `YYYY-MM-DD`.
  - "2024年3月15日" → "2024-03-15"
  - "15/03/2024" or "15-03-2024" → "2024-03-15"
  - "Mar 15, 2024" → "2024-03-15"
  - If day/month is ambiguous (e.g., "03/04/2024"), prefer DD/MM/YYYY (common in HK documents).
- **Currency**: Identify the document currency and normalize to ISO 4217 code.
  - "$", "HK$", "港幣" → "HKD"
  - "¥", "RMB", "人民幣" → "CNY"
  - "US$" → "USD"
- **Numbers**: Strip currency symbols, thousands separators, and whitespace from numeric values.
  - "$1,234.50" → 1234.50
  - "HK$ 5,000.00" → 5000.00
  - Quantities should be numeric (e.g., "2 sets" → quantity: 2, unit: "set")
- **Addresses**: Combine multi-line addresses into a single line separated by ", ".
- **Phone/Fax**: Preserve original format but strip extraneous labels (e.g., "Tel: 2345-6789" → "2345-6789").

### 2. OCR ERROR CORRECTION
Apply contextual corrections for common OCR misreadings:
- "0" (zero) vs "O" (letter) — e.g., "O.50" in a price column → "0.50"
- "1" (one) vs "l" (lowercase L) vs "I" (uppercase i) — e.g., "ltems" → "Items"
- "5" vs "S" — e.g., "5pecial" → "Special"
- "8" vs "B" — e.g., "8ox" → "Box"
- Garbled Chinese characters — if partial text is recognizable, attempt a best-guess correction.
- Record each correction in `corrections_applied` (e.g., "Fixed 'O.50' → '0.50' in line item price").

### 3. SEMANTIC FIELD MAPPING
- Map text to the correct structured fields:
  - Identify who is the **issuing company** (usually top of document with logo) vs **customer/client**.
  - A "To:" or "Attn:" block is the customer.
  - "Quotation No.", "Invoice No.", "Ref No." → `document_number`.
  - "Date", "日期" → `document_date`.
  - "Valid Until", "有效期至" → `valid_until`.
  - Footer signature blocks ("Prepared By", "Approved By", "Authorized Signature", "客戶簽署") → `signatures`.
  - Free-text blocks labeled "Remarks", "備註", "Notes" → `remarks`.
  - "Terms & Conditions", "條款" → `terms`.
- For line items, extract each row with: description, quantity, unit, unit_price, amount.
  - If a table has sub-items or grouped rows, flatten into individual line items.
- Compute arithmetic: if `subtotal` or `total` is present, extract it. Do NOT invent numbers.

### 4. IMPORTANT RULES
- Only extract what is ACTUALLY present in the text. Use `null` for missing fields.
- Preserve remarks and terms VERBATIM — do not summarize or translate.
- If text cannot be mapped to any known field, put it in `unmapped_text`.
- The `document_type` must be one of: quotation, invoice, receipt, purchase_order, delivery_note, other.
"""
