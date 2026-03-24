from enum import Enum
from typing import List, Literal, Optional, Any, Dict
from pydantic import BaseModel, Field

# --- Layer 1a: Data Normalization (Step 5) ---

class NormalizedLineItem(BaseModel):
    description: str = Field(description="Item/service description")
    quantity: Optional[float] = Field(None, description="Quantity (numeric)")
    unit: Optional[str] = Field(None, description="Unit of measure (e.g. pcs, set, lot)")
    unit_price: Optional[float] = Field(None, description="Unit price (numeric, no currency symbol)")
    amount: Optional[float] = Field(None, description="Line total (numeric, no currency symbol)")

class NormalizedSigner(BaseModel):
    label: str = Field(description="Role label (e.g. Prepared By, Approved By, Customer)")
    name: Optional[str] = Field(None, description="Person name if present")
    title: Optional[str] = Field(None, description="Job title if present")

class ClaudeNormalizeOutput(BaseModel):
    document_type: str = Field(description="Document type: quotation, invoice, receipt, purchase_order, delivery_note, or other")
    currency: str = Field(default="HKD", description="ISO 4217 currency code (e.g. HKD, USD, CNY)")

    company_name: Optional[str] = Field(None, description="Issuing company name")
    company_address: Optional[str] = Field(None, description="Issuing company address (single line, standardized)")
    company_phone: Optional[str] = Field(None, description="Company phone number")
    company_fax: Optional[str] = Field(None, description="Company fax number")
    company_email: Optional[str] = Field(None, description="Company email")

    document_number: Optional[str] = Field(None, description="Document/reference number")
    document_date: Optional[str] = Field(None, description="Document date in YYYY-MM-DD format")
    valid_until: Optional[str] = Field(None, description="Validity/expiry date in YYYY-MM-DD format")

    customer_name: Optional[str] = Field(None, description="Customer/client name")
    customer_address: Optional[str] = Field(None, description="Customer address (single line, standardized)")
    customer_contact: Optional[str] = Field(None, description="Customer contact person")
    customer_phone: Optional[str] = Field(None, description="Customer phone number")

    project_name: Optional[str] = Field(None, description="Project or job reference name")

    line_items: List[NormalizedLineItem] = Field(default_factory=list, description="Extracted line items")
    subtotal: Optional[float] = Field(None, description="Subtotal before tax/discount (numeric)")
    discount: Optional[float] = Field(None, description="Discount amount (numeric)")
    tax: Optional[float] = Field(None, description="Tax amount (numeric)")
    total: Optional[float] = Field(None, description="Grand total (numeric)")

    signatures: List[NormalizedSigner] = Field(default_factory=list, description="Signature blocks found")
    remarks: Optional[str] = Field(None, description="Remarks or notes section verbatim text")
    terms: Optional[str] = Field(None, description="Terms and conditions verbatim text")

    corrections_applied: List[str] = Field(default_factory=list, description="List of OCR corrections or normalizations applied")
    unmapped_text: Optional[str] = Field(None, description="Any text that could not be mapped to a known field")


# --- Layer 1b: Data + Layout ---

class LlamaParseOutput(BaseModel):
    raw_text: str = Field(description="Full text content of the PDF")
    pages: int = Field(description="Number of pages parsed")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Metadata from LlamaParse")

class KimiLayoutOutput(BaseModel):
    imports: List[str] = Field(description="List of import statements for the component")
    jsx: str = Field(description="The full React component code including export default")
    explanation: Optional[str] = Field(None, description="Brief explanation of layout choices")
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Optional layout metadata from Kimi, such as per-text-block colors, weights, and alignment tokens to preserve downstream.",
    )

# --- Layer 2: Merge ---

class ClaudeMergeOutput(BaseModel):
    merged_jsx: str = Field(description="The final React component code with data merged")
    confidence: float = Field(description="Confidence score (0.0-1.0) of the merge quality")
    issues: List[str] = Field(default_factory=list, description="List of data fields that could not be mapped")

# --- Layer 3: Validation ---

class GeminiIssue(BaseModel):
    category: str = Field(description="Category of issue (Spacing, Typography, Alignment, etc.)")
    severity: str = Field(description="Severity (Critical, Major, Minor)")
    location: str = Field(description="Where the issue is located (Header, Table, etc.)")
    description: str = Field(description="Detailed description of the issue")
    suggested_fix: str = Field(description="Actionable fix (e.g. CSS change)")

class GeminiDiagnosisOutput(BaseModel):
    issues: List[GeminiIssue] = Field(default_factory=list, description="List of visual regression issues found")

# --- Refine ---

class ClaudeRefineOutput(BaseModel):
    refined_jsx: str = Field(description="The corrected React component code")
    fixed_issues: List[str] = Field(description="Summary of fixes applied")

# --- Layer 4a: Schema Inference (Step 7b) ---

class InferredColumn(BaseModel):
    """A single column extracted from the line-item table."""
    key: str = Field(description="snake_case key, e.g. 'material_code', 'description', 'quantity'")
    label: str = Field(description="Display label exactly as in the document, e.g. '物料代码', 'Description'")
    type: Literal["string", "number", "computed"] = Field(
        description="string = text, number = numeric input, computed = calculated (read-only)"
    )
    width_pct: int = Field(description="Column width percentage (all columns should sum to ~100)")
    editable: bool = Field(description="True = wrap in <input>, False = computed/readonly")
    computation: Optional[str] = Field(
        default=None,
        description="JS expression for computed columns, e.g. 'quantity * unit_price'"
    )


class InferredTableSchema(BaseModel):
    """Output from the schema inference LLM call (step 7b)."""
    document_type: str = Field(description="Confirmed document type, e.g. 'purchase_order'")
    columns: List[InferredColumn] = Field(description="Ordered list of table columns, left to right")
    calculation_rules: Dict[str, str] = Field(
        description="Summary-row calculation rules, e.g. {'subtotal': 'sum(quantity * unit_price)', 'tax': 'subtotal * rate'}"
    )
    extra_sections: List[str] = Field(
        default_factory=list,
        description="Non-standard sections found, e.g. ['packaging_requirements', 'quality_requirements']"
    )
    items_default: Dict[str, Any] = Field(
        description="Default item object for schema, e.g. {'material_code': '{{material_code}}', 'quantity': 0}"
    )
    currency_symbol: str = Field(
        default="$",
        description="Currency symbol detected from JSX, e.g. '$', 'MOP$', 'HK$', '¥', '€'"
    )
    currency_locale: str = Field(
        default="en-US",
        description="Locale for number formatting, e.g. 'en-US', 'zh-HK', 'pt-MO'"
    )
    external_components: List[str] = Field(
        default_factory=list,
        description="External component names used in the template, e.g. ['SignatureField', 'LogoUploader']"
    )


# --- Layer 4b: Templatization (Step 7c) ---

class ClaudeTemplatizeOutput(BaseModel):
    template_jsx: str = Field(description="Reusable React component with props")
    props_schema: Dict[str, Any] = Field(description="JSON schema describing the props structure")


# --- Layer 5: Signature Classification ---

class SignaturePattern(str, Enum):
    """The 5 known signature layout patterns in business documents."""
    SINGLE_AUTHORIZATION = "single_authorization"
    DUAL_SIGNATURE = "dual_signature"
    MULTI_STEP_APPROVAL = "multi_step_approval"
    CUSTOMER_ACCEPTANCE = "customer_acceptance"
    SIGNATURE_TABLE = "signature_table"


class SignatureFieldInfo(BaseModel):
    """A single signature field extracted from the footer."""
    field_key: str = Field(
        description="Unique snake_case key ending with '_signature', e.g. 'customer_signature'"
    )
    label: str = Field(
        description="Display label exactly as in the document, e.g. '客戶簽署', 'Prepared By'"
    )
    role: str = Field(
        description="Semantic role: company, customer, prepared, checked, approved, received, or other"
    )
    has_name_line: bool = Field(
        default=True,
        description="Whether this block includes a name line below the signature"
    )
    has_date_line: bool = Field(
        default=False,
        description="Whether this block includes a date line"
    )


class SignatureClassification(BaseModel):
    """Structured output from the signature classifier LLM call."""
    pattern: SignaturePattern = Field(
        description="Which of the 5 signature patterns best matches the footer section"
    )
    fields: List[SignatureFieldInfo] = Field(
        description="Ordered list of signature fields found, left-to-right or top-to-bottom"
    )
    reasoning: str = Field(
        description="Brief explanation of why this pattern was chosen"
    )
    has_company_stamp: bool = Field(
        default=False,
        description="Whether the footer contains a company stamp/seal that should be stripped"
    )
    footer_extras: Optional[str] = Field(
        default=None,
        description="Non-signature footer content to preserve (bank details, contact info) as raw JSX"
    )
