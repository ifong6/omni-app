from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, Any, List

from feature.template_engine.interfaces.base_interfaces import IPDFParser
from feature.template_engine.models.template_models import TemplateStructure, FormField


class ExtractionStrategy(ABC):
    def __init__(self, pdf_parser: IPDFParser):
        self.pdf_parser = pdf_parser

    @abstractmethod
    def extract(self, pdf_path: Path, schema: List[Dict] = None) -> Dict[str, Any]:
        pass


class InitialStrategy(ExtractionStrategy):
    def extract(self, pdf_path: Path, schema: List[Dict] = None) -> Dict[str, Any]:
        """High-token cost, extracts layout + data."""
        return self.pdf_parser.analyze_pdf_vision(pdf_path)


class AutofillStrategy(ExtractionStrategy):
    def extract(self, pdf_path: Path, schema: List[Dict] = None) -> Dict[str, Any]:
        """Low-token cost, extracts only data based on an existing schema."""
        if not schema:
            raise ValueError("Schema is required for AutofillStrategy")
        return self.pdf_parser.extract_json_only(pdf_path, schema)
