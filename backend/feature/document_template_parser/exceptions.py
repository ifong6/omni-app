"""Domain exceptions for document template parser.

Following hexagonal architecture - these are domain-level exceptions
that adapters and infrastructure can catch and map to transport-specific errors.
"""


class TemplateParserException(Exception):
    """Base exception for all template parser errors."""
    pass


class UnsupportedDocumentException(TemplateParserException):
    """Raised when a document exceeds supported constraints.

    Attributes:
        message: Human-readable error message
        page_count: Number of pages in the document
    """

    def __init__(self, message: str, page_count: int):
        self.page_count = page_count
        super().__init__(message)
