"""
Extraction Models

Pydantic models for template structure extraction.
These models define the schema for extracted data and are used by LlamaExtract.
"""
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class TemplateField(BaseModel):
    """
    A single field in a template - structure only, no values.
    
    This model is used both for extraction (via LlamaExtract) and for
    representing fields in the application.
    
    Attributes:
        key: Canonical internal key (e.g., 'customer_name', 'total_amount')
        label: UI-facing label (e.g., 'Customer Name', 'Total Amount')
        field_type: One of: text, number, date, currency, table
        order_index: Display order (lower numbers first)
        section: Section/group name (e.g., 'Header', 'Customer', 'Totals')
        metadata: Additional config (source_header, required, columns for tables)
        source_header: Original PDF header text (legacy, moved to metadata)
        required: Whether this field is required (legacy, moved to metadata)
    """
    key: str = Field(
        description="Canonical internal key (e.g., 'customer_name', 'total_amount')"
    )
    label: str = Field(
        description="UI-facing label (e.g., 'Customer Name', 'Total Amount')"
    )
    field_type: str = Field(
        description="Field type: text, number, date, currency, table"
    )
    order_index: int = Field(
        default=0,
        description="Display order (lower numbers first)"
    )
    section: Optional[str] = Field(
        default=None,
        description="Section/group name (e.g., 'Header', 'Customer', 'Totals')"
    )
    metadata: Dict = Field(
        default_factory=dict,
        description="Additional field config (source_header, required, columns for tables)"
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
    Template structure extracted from PDF - headers/fields only, no values.
    
    This is the main extraction result from LlamaExtract.
    
    Attributes:
        doc_type: Document type (quotation, invoice, receipt, etc.)
        fields: List of fields/headers found in the document
        layout_html: HTML layout/structure of the document
        metadata: Additional metadata (page count, dimensions, etc.)
    """
    doc_type: str = Field(
        description="Document type: quotation, invoice, receipt, contract, purchase-order"
    )
    fields: List[TemplateField] = Field(
        description="List of fields/headers found in the document"
    )
    layout_html: Optional[str] = Field(
        default=None,
        description="HTML layout/structure of the document"
    )
    metadata: Dict = Field(
        default_factory=dict,
        description="Additional metadata (page count, dimensions, etc.)"
    )
    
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
