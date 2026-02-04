from typing import Dict, List, Optional
from pydantic import BaseModel, Field, validator
import re
import datetime


class TableColumn(BaseModel):
    """A single column in a table field, extracted from the document's table headers."""
    header_text: str = Field(description="The exact text of the column header")
    semantic_key: str = Field(description="Snake_case english key")


class FormField(BaseModel):
    """A single field extracted from the document with its value."""
    label: str = Field(description="The label on the document")
    value: str = Field(description="The value text extracted")
    key: str = Field(description="English snake_case key")
    field_type: str = Field(
        default="text",
        description="Field data type inferred by the extractor. Must be one of: text, number, date, currency"
    )

    @validator('value', pre=True, always=True)
    def validate_value_type(cls, v, values, **kwargs):
        field_type = values.get('field_type', 'text')
        
        if v is None:
            return v

        if field_type in ('number', 'currency'):
            # Remove common currency symbols and commas for validation
            cleaned_v = re.sub(r'[$,]', '', str(v))
            if cleaned_v.strip():
                try:
                    float(cleaned_v)
                except (ValueError, TypeError):
                    raise ValueError(f"Value '{v}' is not a valid {field_type}")
        elif field_type == 'date':
            # This is a basic example; a real implementation would handle more formats
            try:
                # Example: try parsing a common format
                if isinstance(v, str):
                    datetime.datetime.strptime(v, '%Y-%m-%d')
            except (ValueError, TypeError):
                # We could try other formats or just log a warning
                # For now, we'll let it pass if it fails parsing
                pass
        return v


class TemplateField(BaseModel):
    """
    A single field in a template - structure only, no values.

    This model is used both for extraction (via LlamaExtract) and for
    representing fields in the application.
    """
    key: str = Field(
        description="Semantic English snake_case variable name (e.g., 'order_number', 'customer_name', 'total_amount'). Must be unique. NEVER use non-ASCII characters or spaces."
    )
    label: str = Field(
        description="Exact field header/label text from the document in original language (e.g., '訂單編號', 'Customer Name', '合計', 'Total'). This is what the user sees."
    )
    field_type: str = Field(
        description="Field data type. Must be exactly one of: text, number, date, currency, table"
    )
    order_index: int = Field(
        default=0,
        description="Display order (lower numbers first)"
    )
    section: Optional[str] = Field(
        default=None,
        description="Section/group name (e.g., 'Header', 'Customer', 'Totals')"
    )
    columns: Optional[List[TableColumn]] = Field(
        default=None,
        description="For table fields only: list of column definitions extracted from the table headers in the document"
    )
    metadata: Dict = Field(
        default_factory=dict,
        description="Additional field config (source_header, required)"
    )

    # Legacy fields for backward compatibility (moved to metadata in DB)
    source_header: Optional[str] = Field(
        default=None,
        description="Original PDF header text"
    )
    required: bool = Field(
        default=False,
        description="Whether this field is required"
    )
    
    def to_db_dict(self) -> Dict:
        """
        Convert to dictionary format for database storage.
        Moves legacy fields into metadata.
        """
        metadata = self.metadata.copy()
        
        if self.source_header:
            metadata["source_header"] = self.source_header
        if self.required:
            metadata["required"] = self.required
            
        return {
            "key": self.key,
            "label": self.label,
            "field_type": self.field_type,
            "order_index": self.order_index,
            "section": self.section,
            "metadata": metadata,
        }


class TemplateStructure(BaseModel):
    """
    Template structure extracted from PDF with actual data values.

    This is the main extraction result from LlamaExtract.
    """
    doc_type: str = Field(
        description="Document type based on title and content. Must be exactly one of: quotation, purchase-order, invoice, receipt, delivery-order"
    )
    fields: List[FormField] = Field(
        description="List of extracted fields with actual values from the document."
    )
    table_headers: List[TableColumn] = Field(
        default_factory=list,
        description="Definition of table columns"
    )
    layout_html: Optional[str] = Field(
        default=None,
        description="HTML layout/structure of the document"
    )
    metadata: Dict = Field(
        default_factory=dict,
        description="Additional metadata (page count, dimensions, etc.)"
    )

    @validator('doc_type')
    def validate_doc_type(cls, v):
        allowed_types = {'quotation', 'purchase-order', 'invoice', 'receipt', 'delivery-order'}
        if v not in allowed_types:
            raise ValueError(f"doc_type must be one of {allowed_types}")
        return v
    
    def to_dict(self) -> Dict:
        """Convert to dictionary format."""
        return {
            "doc_type": self.doc_type,
            "fields": [f.model_dump() if hasattr(f, 'model_dump') else f for f in self.fields],
            "layout_html": self.layout_html,
            "metadata": self.metadata,
        }


class FilledField(BaseModel):
    """
    A template field with its value filled in.
    
    Used in autofill results.
    """
    key: str
    label: str
    field_type: str
    value: Optional[str] = None
    order_index: int = 0
    section: Optional[str] = None
    metadata: Dict = Field(default_factory=dict)


class FilledTemplate(BaseModel):
    """
    A template with all fields filled with extracted values.
    
    Result of the autofill operation.
    """
    template_id: Optional[str] = None
    template_name: Optional[str] = None
    doc_type: str
    fields: List[FilledField]
    layout_html: str
    filled_at: Optional[str] = None
