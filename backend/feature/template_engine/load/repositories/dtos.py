# repositories/dtos.py
from dataclasses import dataclass, field
from typing import Dict, Optional, Any

from feature.template_engine.models.template_models import FormField


@dataclass
class TemplateFieldDTO:
    """
    Data Transfer Object for Template Fields.
    Decouples the API/UI layer from the Database Schema.
    """
    key: str
    field_type: str
    label: Optional[str] = None
    section: Optional[str] = None
    order_index: int = 0
    # Additional properties (columns, required, source_header) go here
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_form_field(cls, form_field: FormField, order_index: int) -> 'TemplateFieldDTO':
        # Use the original field_type from the form field if available
        field_type = getattr(form_field, 'field_type', 'text')
        # Apply heuristics to override if needed based on the key name
        if "date" in form_field.key.lower():
            field_type = "date"
        elif "amount" in form_field.key.lower() or "price" in form_field.key.lower():
            field_type = "currency"
            
        return cls(
            key=form_field.key,
            label=form_field.label,
            field_type=field_type,
            order_index=order_index
        )
        
    def to_db_record(self, template_id: str) -> Dict[str, Any]:
        """Converts DTO to the specific database dictionary format."""
        # Ensure label falls back to key if empty
        label_val = self.label if self.label else self.key
        
        return {
            "template_id": template_id,
            "key": self.key,
            "label": label_val,
            "field_type": self.field_type,
            "order_index": self.order_index,
            "section": self.section,
            "metadata": self.metadata,
        }
