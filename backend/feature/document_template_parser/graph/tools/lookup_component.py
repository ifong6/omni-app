from typing import Dict, Any, List, Optional
from pathlib import Path
from ...services.component_registry.registry import ComponentRegistry
from ...config.settings import settings

# Initialize registry on import or usage
# We assume settings.COMPONENTS_DIR points to backend/feature/.../components/ui
# Currently settings uses "./components/ui" which is relative to execution root.
# We should probably make it relative to the package for portability.

# For now, default to relative path within this package structure
PACKAGE_ROOT = Path(__file__).parent.parent.parent
COMPONENTS_DIR = PACKAGE_ROOT / "components/ui"

registry = ComponentRegistry(COMPONENTS_DIR)
registry.scan()

def list_components() -> List[str]:
    """List all available shadcn/UI components."""
    if not registry.components:
        registry.scan()
    return registry.list_components()

def lookup_component(name: str) -> Optional[Dict[str, Any]]:
    """
    Retrieve details of a specific component by name (e.g., 'Table', 'Card').
    Returns component metadata including path and content.
    """
    # Normalize case (e.g. "table" -> "Table" logic or case-insensitive search)
    # Registry currently keys by filename stem (e.g. "table").
    
    # Try exact match
    comp = registry.get_component(name)
    if comp:
        return comp
        
    # Try lowercase match
    comp = registry.get_component(name.lower())
    if comp:
        return comp
        
    # Try singular/plural heuristic? No, stick to exact/lower.
    return None
