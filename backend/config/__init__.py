"""
Configuration module for the backend.
"""
from util_services.supabase_client import get_supabase_client, supabase

__all__ = ["get_supabase_client", "supabase"]
