from pathlib import Path
from typing import Dict, Any, List

class ComponentRegistry:
    def __init__(self, root_dir: Path):
        self.root_dir = root_dir
        self.components: Dict[str, Dict[str, Any]] = {}
        
    def scan(self):
        """Scan components/ui directory for .tsx files."""
        if not self.root_dir.exists():
            return
            
        for path in self.root_dir.glob("*.tsx"):
            name = path.stem
            # Simple content reading for now
            content = path.read_text(encoding="utf-8")
            self.components[name] = {
                "name": name,
                "path": str(path),
                "content": content,
                # In real app, parse exports/props here
            }
            
    def list_components(self) -> List[str]:
        return list(self.components.keys())
        
    def get_component(self, name: str) -> Dict[str, Any]:
        return self.components.get(name)

# Global instance will be created in app startup or lookup tool
