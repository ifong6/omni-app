# repositories/exceptions.py

class TemplateRepositoryError(Exception):
    """Base exception for template repository operations."""
    pass


class ValidationError(TemplateRepositoryError):
    """Exception for input validation errors."""
    pass