"""
V3 Template Service for finance agent template filling.
Handles file-based template retrieval and JSX hydration.
"""
from typing import Optional, Dict, Any
from pathlib import Path
import json
import logging
from shared.constants import TEMPLATE_STORAGE_DIR

logger = logging.getLogger(__name__)


class V3TemplateService:
    """Handles V3 template retrieval and filling."""

    def fill_template(
        self,
        user_id: str,
        doc_type: str,
        data: Dict[str, Any],
        client_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Fill template with data.

        Args:
            user_id: User identifier (reserved for future multi-tenant support)
            doc_type: Document type (quotation, invoice, etc.)
            data: Extracted data dictionary with keys matching schema
            client_name: Optional client name — a template whose file name
                contains it is preferred over the active/first template

        Returns:
            {
                "template_name": str,
                "jsx_code": str,        # Filled JSX
                "schema": dict,         # Original schema
                "doc_type": str
            }
            or None if template not found
        """
        try:
            # 1. Find active template (V3 file-based)
            template_info = self._find_active_template(user_id, doc_type, client_name)
            if not template_info:
                logger.info(f"No active template found for doc_type={doc_type}")
                return None

            # 2. Load JSX skeleton
            jsx_skeleton = self._load_jsx(template_info["jsx_path"])

            # 3. Hydrate JSX with data
            filled_jsx = self._hydrate_jsx(jsx_skeleton, data, template_info["schema"])

            logger.info(f"Successfully filled template: {template_info['name']}")
            return {
                "template_name": template_info["name"],
                "jsx_code": filled_jsx,
                "schema": template_info["schema"],
                "doc_type": doc_type
            }

        except Exception as e:
            logger.error(f"Error filling template for doc_type={doc_type}: {e}", exc_info=True)
            return None

    def _find_active_template(
        self, user_id: str, doc_type: str, client_name: Optional[str] = None
    ) -> Optional[Dict]:
        """
        Find active V3 template for doc_type.

        Strategy:
        1. Prefer a template whose file name contains client_name (if given)
        2. Look for templates marked with "x-active": true in schema
        3. If none marked active, use first template found
        4. Support multi-tenant: future enhancement for user-specific templates

        Args:
            user_id: User identifier (reserved for future use)
            doc_type: Document type
            client_name: Optional client name to match against template names

        Returns:
            {
                "name": str,
                "jsx_path": Path,
                "schema": dict
            }
            or None if not found
        """
        doc_dir = TEMPLATE_STORAGE_DIR / doc_type
        if not doc_dir.exists():
            logger.info(f"Template directory not found: {doc_dir}")
            return None

        # Collect all valid templates with their schemas
        templates = []
        jsx_files = sorted(doc_dir.glob("*.jsx"))

        for jsx_path in jsx_files:
            # Look for matching schema file
            # Example: "Chunpak Quotation.jsx" → "Chunpak Quotation_schema.json"
            schema_path = doc_dir / f"{jsx_path.stem}_schema.json"

            # Try alternate naming if not found
            if not schema_path.exists():
                # Remove common suffixes and try again
                base_name = jsx_path.stem.replace("_template", "").replace("Template", "")
                if base_name:
                    schema_path = doc_dir / f"{base_name}_schema.json"

            if schema_path.exists():
                try:
                    schema = json.loads(schema_path.read_text(encoding="utf-8"))
                    is_active = schema.get("x-active", False)

                    templates.append({
                        "name": jsx_path.stem,
                        "jsx_path": jsx_path,
                        "schema": schema,
                        "is_active": is_active
                    })
                except json.JSONDecodeError as e:
                    logger.warning(f"Corrupted schema file {schema_path}: {e}")
                    continue

        if not templates:
            logger.warning(f"No valid templates found in {doc_dir}")
            return None

        # Client-specific template wins (file name contains the client name)
        if client_name:
            needle = client_name.strip().lower()
            if needle:
                for template in templates:
                    if needle in template["name"].lower():
                        logger.info(f"Found client-matched template: {template['name']}")
                        return template

        # Prioritize templates marked as active
        active_templates = [t for t in templates if t["is_active"]]

        if active_templates:
            # Use first active template
            template = active_templates[0]
            logger.info(f"Found active template: {template['name']}")
            return template
        else:
            # Fallback to first template if none marked active
            template = templates[0]
            logger.info(f"No active template marked, using first: {template['name']}")
            return template

    def _load_jsx(self, jsx_path: Path) -> str:
        """Load JSX skeleton from file."""
        return jsx_path.read_text(encoding="utf-8")

    def _escape_for_jsx(self, value: str) -> str:
        """
        Escape a string value for safe injection into JSX.

        Prevents XSS by escaping HTML/JSX special characters and JavaScript
        template literal syntax.

        Args:
            value: Raw string value to escape

        Returns:
            Escaped string safe for JSX embedding
        """
        # Order matters: & must be escaped first to avoid double-escaping
        value = value.replace("&", "&amp;")
        value = value.replace("<", "&lt;")
        value = value.replace(">", "&gt;")
        value = value.replace("{", "&#123;")
        value = value.replace("}", "&#125;")
        value = value.replace('"', "&quot;")
        value = value.replace("'", "&#39;")
        value = value.replace("`", "&#96;")
        # Prevent event handler injection
        value = value.replace("javascript:", "javascript&#58;")
        return value

    def _hydrate_jsx(
        self,
        jsx_skeleton: str,
        data: Dict[str, Any],
        schema: Dict[str, Any]
    ) -> str:
        """
        Hydrate JSX skeleton with actual data.

        Handles:
        - Simple placeholders: {{key}}
        - Array fields: detects {items.map(...)} and injects array data
        - Numeric formatting: preserves numbers
        - XSS prevention: escapes all string values

        Args:
            jsx_skeleton: JSX template string with {{placeholders}}
            data: Extracted data dictionary
            schema: Template schema for array field detection

        Returns:
            Filled JSX string with XSS-safe values
        """
        filled = jsx_skeleton

        # 1. Hydrate array fields first (items, etc.)
        filled = self._hydrate_arrays(filled, data, schema)

        # 2. Replace simple placeholders
        for key, value in data.items():
            # Skip arrays - already handled
            if isinstance(value, (list, dict)):
                continue

            placeholder = f"{{{{{key}}}}}"

            if isinstance(value, str):
                # XSS-safe escaping for JSX
                escaped_value = self._escape_for_jsx(value)
                filled = filled.replace(placeholder, escaped_value)
            elif isinstance(value, (int, float)):
                filled = filled.replace(placeholder, str(value))
            elif value is None:
                # Replace None with empty string
                filled = filled.replace(placeholder, "")

        return filled

    def _hydrate_arrays(
        self,
        jsx_skeleton: str,
        data: Dict[str, Any],
        schema: Dict[str, Any]
    ) -> str:
        """
        Hydrate array fields like items.

        Strategy: Find .map() calls for array fields in schema,
        duplicate the map body for each item, fill item placeholders.

        Args:
            jsx_skeleton: JSX template
            data: Extracted data with array fields
            schema: Schema defining array field structure

        Returns:
            JSX with arrays hydrated
        """
        import re

        filled = jsx_skeleton
        schema_props = schema.get("properties", {})

        # Find array fields in schema
        for field_name, field_schema in schema_props.items():
            if field_schema.get("type") != "array":
                continue

            # Check if data has this array field
            if field_name not in data or not isinstance(data[field_name], list):
                continue

            items_data = data[field_name]

            # Find {field_name.map(...)} in JSX
            # Pattern: {items.map((item, index) => (...item JSX...))}
            map_pattern = rf'\{{{field_name}\.map\((.*?)\)\}}'

            match = re.search(map_pattern, filled, re.DOTALL)
            if not match:
                continue

            # Extract map body
            map_content = match.group(0)

            # Find the arrow function body
            # Look for: (item, index) => (JSX content)
            arrow_pattern = r'\((.*?)\)\s*=>\s*\((.*?)\)'
            arrow_match = re.search(arrow_pattern, map_content, re.DOTALL)

            if not arrow_match:
                # Try alternative pattern: (item, index) => <JSX/>
                arrow_pattern = r'\((.*?)\)\s*=>\s*(<.*?>)'
                arrow_match = re.search(arrow_pattern, map_content, re.DOTALL)

            if not arrow_match:
                continue

            params = arrow_match.group(1).strip()
            item_template = arrow_match.group(2).strip()

            # Parse param names (item, index)
            param_names = [p.strip() for p in params.split(',')]
            item_param = param_names[0] if param_names else "item"
            index_param = param_names[1] if len(param_names) > 1 else "index"

            # Generate JSX for each item
            rendered_items = []
            for idx, item in enumerate(items_data):
                item_jsx = item_template

                # Replace {item.field} with actual values (XSS-safe)
                for item_key, item_value in item.items():
                    item_placeholder = f"{{{item_param}.{item_key}}}"

                    if isinstance(item_value, str):
                        # Use XSS-safe escaping for array items too
                        escaped = self._escape_for_jsx(item_value)
                        item_jsx = item_jsx.replace(item_placeholder, escaped)
                    elif isinstance(item_value, (int, float)):
                        item_jsx = item_jsx.replace(item_placeholder, str(item_value))

                # Replace {index} with actual index
                item_jsx = item_jsx.replace(f"{{{index_param}}}", str(idx))

                rendered_items.append(item_jsx)

            # Replace map call with rendered items
            rendered_jsx = "\n".join(rendered_items)
            filled = filled.replace(map_content, rendered_jsx)

        return filled
