from datetime import datetime
from typing import List, Dict, Optional, Union, Any
import logging

from feature.template_engine.interfaces.base_interfaces import ITemplateRepository
from feature.template_engine.models.template_models import FormField
from shared.constants import (
    VALID_DOMAINS,
    VALID_DOC_TYPES,
    VALID_FIELD_TYPES,
    DOC_TYPE_TITLES,
    DEFAULT_DOC_TYPE,
    DEFAULT_DOMAIN,
    DEFAULT_FIELD_TYPE,
)
from .repo_client import SupabaseDB
from .exceptions import TemplateRepositoryError, ValidationError
from .dtos import TemplateFieldDTO

class SupabaseTemplateRepository(ITemplateRepository):
    """
    Repository class for template database operations.
    """
    
    def __init__(self, db: SupabaseDB):
        self.db = db

    def save_template_definition(self, user_id: str, html: str, fields: List[FormField], name: Optional[str] = None, doc_type: str = DEFAULT_DOC_TYPE, layout_html_path: Optional[str] = None) -> str:
        """
        Persists the Master Template and returns a unique ID.
        
        Note: HTML is stored in Supabase Storage, not in the database.
        Only the storage path (layout_html_path) is stored in PostgreSQL.
        """
        if not name:
            doc_label = DOC_TYPE_TITLES.get(doc_type, doc_type.replace("-", " ").title())
            name = doc_label
        
        # Store only the path as real content, but keep layout_html as an
        # empty string to satisfy the NOT NULL constraint in the database.
        template_data = {
            "user_id": user_id,
            "name": name,
            "layout_html": "",  # placeholder to satisfy NOT NULL, no HTML stored
            "layout_html_path": layout_html_path,  # Store path instead of HTML
            "doc_type": doc_type,
            "domain": DEFAULT_DOMAIN
        }
        
        created_template = self._execute_query("insert", "quo_templates", data=template_data)
        if not created_template:
            raise TemplateRepositoryError("Failed to create template.")
            
        template_id = created_template[0]["id"]
        
        field_dtos = [TemplateFieldDTO.from_form_field(f, index) for index, f in enumerate(fields)]
        self.add_fields(template_id, field_dtos)
        
        return template_id

    def fetch_template(self, template_id: str) -> Dict[str, Any]:
        """Retrieves the Master Template skeleton and schema."""
        template = self.get_with_fields(template_id)
        if not template:
            raise TemplateRepositoryError(f"Template with id {template_id} not found.")
        return template

    def _execute_query(self, action: str, table: str, data: Optional[Dict] = None, filters: Optional[Dict] = None) -> List[Dict]:
        try:
            self.db.connect()
            result = self.db.run(action=action, table=table, data=data, filters=filters)
            if result is None: return []
            if isinstance(result, dict) and "rows_affected" in result: return [] 
            return result
        except ValidationError:
            raise
        except Exception as e:
            raise TemplateRepositoryError(f"Database operation failed ({action} on {table}): {str(e)}") from e

    def _enrich_template(self, template: Dict) -> Dict:
        fields_rows = self._execute_query("select", "template_fields", filters={"template_id": template["id"]})
        if fields_rows:
            fields_rows.sort(key=lambda x: x['order_index'])
            # We keep _transform_field_out to ensure API response consistency
            template["fields"] = [self._transform_field_out(f) for f in fields_rows]
        else:
            template["fields"] = []
        
        # Load HTML from storage if layout_html_path exists and layout_html is not already present
        if template.get("layout_html_path") and not template.get("layout_html"):
            try:
                from shared.supabase_storage import download_template_html
                template["layout_html"] = download_template_html(template["layout_html_path"])
            except Exception as e:
                # If download fails, log warning but don't fail the request
                # This allows templates to be fetched even if storage is temporarily unavailable
                logger = logging.getLogger(__name__)
                logger.warning(f"Failed to load HTML from storage for template {template.get('id')}: {e}")
                template["layout_html"] = ""  # Set empty string as fallback
        
        return template

    @staticmethod
    def _transform_field_out(field_row: Dict) -> Dict:
        """Formats database record into API response structure."""
        result = field_row.copy()
        metadata = result.get("metadata", {}) or {}
        # Flatten specific keys if they exist in metadata for easier consumption
        for key in ["source_header", "required", "columns"]:
            if key in metadata: result[key] = metadata[key]
        return result

    def _validate_enum(self, value: str, valid_set: set, name: str):
        if value not in valid_set:
            raise ValidationError(f"Invalid {name} '{value}'. Valid values: {valid_set}")
    
    def create(self, user_id: str, name: str, layout_html: str, domain: str = DEFAULT_DOMAIN, doc_type: str = DEFAULT_DOC_TYPE) -> Dict:
        self._validate_enum(domain, VALID_DOMAINS, "domain")
        self._validate_enum(doc_type, VALID_DOC_TYPES, "doc_type")
        
        data = {
            "user_id": user_id, "domain": domain,
            "doc_type": doc_type, "name": name, "layout_html": layout_html,
        }
        result = self._execute_query("insert", "quo_templates", data=data)
        if not result: raise TemplateRepositoryError("Created template but no data returned.")
        return result[0]
    
    def get(self, template_id: str) -> Optional[Dict]:
        result = self._execute_query("select", "quo_templates", filters={"id": template_id})
        return result[0] if result else None
    
    def get_with_fields(self, template_id: str) -> Optional[Dict]:
        template = self.get(template_id)
        return self._enrich_template(template) if template else None
    
    def get_by_user(self, user_id: str, doc_type: Optional[str] = None, domain: str = DEFAULT_DOMAIN) -> List[Dict]:
        filters = {"user_id": user_id, "domain": domain}
        if doc_type:
            self._validate_enum(doc_type, VALID_DOC_TYPES, "doc_type")
            filters["doc_type"] = doc_type
            
        templates = self._execute_query("select", "quo_templates", filters=filters)
        if templates:
            templates.sort(key=lambda x: x['created_at'], reverse=True)
            for t in templates: self._enrich_template(t)
        return templates

    def update(self, template_id: str, **kwargs) -> Optional[Dict]:
        update_data = {"updated_at": datetime.utcnow().isoformat()}
        allowed_updates = {"name", "layout_html", "layout_html_path"}
        for key, value in kwargs.items():
            if key not in allowed_updates: 
                continue
            if value is not None: 
                update_data[key] = value
        result = self._execute_query("update", "quo_templates", data=update_data, filters={"id": template_id})
        return result[0] if result else None

    def delete(self, template_id: str) -> bool:
        """
        Delete template from database and its HTML file from Supabase Storage.
        
        Args:
            template_id: UUID of the template to delete
            
        Returns:
            True if deletion succeeded
            
        Note:
            If storage deletion fails, the database record is still deleted.
            This ensures templates can be removed even if storage is temporarily unavailable.
        """
        # Fetch template first to get layout_html_path before deletion
        template = self.get(template_id)
        
        # Delete HTML file from storage if it exists
        if template and template.get("layout_html_path"):
            try:
                from shared.supabase_storage import delete_template_html
                delete_template_html(template["layout_html_path"])
            except Exception as e:
                # Log warning but continue with database deletion
                logger = logging.getLogger(__name__)
                logger.warning(f"Failed to delete template HTML from storage for template {template_id}: {e}")
        
        # Delete template record from database
        self._execute_query("delete", "quo_templates", filters={"id": template_id})
        return True

    def add_fields(self, template_id: str, fields: List[Union[Dict, TemplateFieldDTO]]) -> List[Dict]:
        if not fields: return []
        results = []
        for idx, item in enumerate(fields):
            if isinstance(item, dict):
                field_type = item.get("field_type", DEFAULT_FIELD_TYPE)
                self._validate_enum(field_type, VALID_FIELD_TYPES, "field_type")
                
                metadata = item.get("metadata", {}).copy()
                
                dto = TemplateFieldDTO(
                    key=item.get("key", ""), 
                    field_type=field_type, 
                    label=item.get("label"), 
                    section=item.get("section"), 
                    order_index=item.get("order_index", idx), 
                    metadata=metadata
                )
            else:
                dto = item
                self._validate_enum(dto.field_type, VALID_FIELD_TYPES, "field_type")
            
            record_data = dto.to_db_record(template_id)
            res = self._execute_query("insert", "template_fields", data=record_data)
            if res: results.append(res[0])
        return results

    def create_from_structure(self, user_id: str, structure: Dict, name: Optional[str] = None) -> Dict:
        doc_type = structure.get("doc_type", DEFAULT_DOC_TYPE)
        if doc_type not in VALID_DOC_TYPES: doc_type = DEFAULT_DOC_TYPE
        doc_label = DOC_TYPE_TITLES.get(doc_type, doc_type.replace("-", " ").title())
        final_name = f"{doc_label} - {name}" if name else doc_label
        
        template = self.create(user_id=user_id, name=final_name, layout_html=structure.get("layout_html", ""), doc_type=doc_type)
        try:
            fields = structure.get("fields", [])
            if fields: self.add_fields(template["id"], fields)
            return self.get_with_fields(template["id"])
        except Exception as e:
            self.delete(template["id"])
            raise TemplateRepositoryError(f"Failed to process structure. Rolled back template creation. Error: {str(e)}") from e

    def find_matching(self, user_id: str, doc_type: str = DEFAULT_DOC_TYPE, domain: str = DEFAULT_DOMAIN) -> Optional[Dict]:
        templates = self.get_by_user(user_id=user_id, doc_type=doc_type, domain=domain)
        return templates[0] if templates else None


# ==============================================================================
# Backward Compatibility - Standalone Functions
# ==============================================================================
# These functions provide backward compatibility with code expecting functions.

import os
from dotenv import load_dotenv

load_dotenv()

_DEFAULT_TPL_SCHEMA = "user_template"

def _get_default_repo() -> SupabaseTemplateRepository:
    """Get a default repository instance."""
    schema = os.getenv("TPL_SCHEMA", _DEFAULT_TPL_SCHEMA).strip()
    if not schema:
        schema = _DEFAULT_TPL_SCHEMA
    db = SupabaseDB(schema=schema)
    return SupabaseTemplateRepository(db)


def create_template(user_id: str, name: str, layout_html: str, 
                    domain: str = DEFAULT_DOMAIN, doc_type: str = DEFAULT_DOC_TYPE) -> Dict:
    return _get_default_repo().create(user_id, name, layout_html, domain, doc_type)


def add_template_fields(template_id: str, fields: List[Dict]) -> List[Dict]:
    return _get_default_repo().add_fields(template_id, fields)


def get_template(template_id: str) -> Optional[Dict]:
    return _get_default_repo().get(template_id)


def get_template_with_fields(template_id: str) -> Optional[Dict]:
    return _get_default_repo().get_with_fields(template_id)


def get_templates_by_user(user_id: str, doc_type: Optional[str] = None, 
                           domain: str = DEFAULT_DOMAIN) -> List[Dict]:
    return _get_default_repo().get_by_user(user_id, doc_type, domain)


def get_templates_by_company(company_id: str, doc_type: Optional[str] = None) -> List[Dict]:
    """Deprecated: Use get_templates_by_user instead."""
    return _get_default_repo().get_by_user(company_id, doc_type)


def delete_template(template_id: str) -> bool:
    return _get_default_repo().delete(template_id)


def update_template(template_id: str, name: Optional[str] = None, 
                    layout_html: Optional[str] = None) -> Optional[Dict]:
    return _get_default_repo().update(template_id, name=name, layout_html=layout_html)


def create_template_from_structure(user_id: str, structure: Dict, 
                                   name: Optional[str] = None) -> Dict:
    return _get_default_repo().create_from_structure(user_id, structure, name)


def find_matching_template(user_id: str, 
                           doc_type: str = DEFAULT_DOC_TYPE, domain: str = DEFAULT_DOMAIN) -> Optional[Dict]:
    return _get_default_repo().find_matching(user_id, doc_type, domain)
