# repositories/dtos.py
from dataclasses import dataclass, field
from typing import Dict, Optional, Any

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