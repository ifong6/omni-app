"""
Supabase Client Configuration

This module provides a singleton Supabase client for database operations.
Configuration is loaded from environment variables.

Required environment variables:
- SUPABASE_URL: Your Supabase project URL
- SUPABASE_KEY: Your Supabase service role key (for server-side operations)
                or anon key (for client-side operations with RLS)
"""
import os
from functools import lru_cache
from typing import Optional

from dotenv import load_dotenv
from supabase import create_client, Client

# Load environment variables
load_dotenv()


class SupabaseClientError(Exception):
    """Exception raised when Supabase client configuration fails."""
    pass


@lru_cache(maxsize=1)
def get_supabase_client() -> Client:
    """
    Get the Supabase client singleton.
    
    Uses lru_cache to ensure only one client instance is created.
    
    Returns:
        Client: Supabase client instance
        
    Raises:
        SupabaseClientError: If required environment variables are not set
    """
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    
    if not supabase_url:
        raise SupabaseClientError(
            "SUPABASE_URL environment variable is not set. "
            "Please add it to your .env file."
        )
    
    if not supabase_key:
        raise SupabaseClientError(
            "SUPABASE_KEY environment variable is not set. "
            "Please add it to your .env file."
        )
    
    return create_client(supabase_url, supabase_key)


# Convenience singleton (lazy initialization)
# Usage: from config.supabase_client import supabase
def _get_client() -> Client:
    """Lazy getter for the supabase client."""
    return get_supabase_client()


class _SupabaseClientProxy:
    """
    Proxy class that lazily initializes the Supabase client.
    This allows importing `supabase` without immediately failing if env vars are missing.
    """
    _client: Optional[Client] = None
    
    def __getattr__(self, name):
        if self._client is None:
            self._client = get_supabase_client()
        return getattr(self._client, name)


supabase = _SupabaseClientProxy()
