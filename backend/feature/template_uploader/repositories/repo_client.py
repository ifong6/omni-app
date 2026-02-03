# repositories/repo_client.py
import os
import json
import psycopg2
import psycopg2.extras
from psycopg2 import sql
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from dotenv import load_dotenv

# Load env from project root (parent of backend/)
_project_root = Path(__file__).resolve().parents[4]
load_dotenv(dotenv_path=_project_root / ".env", override=False)
load_dotenv(dotenv_path=_project_root / ".env.local", override=True)

class SupabaseDB:
    def __init__(self, schema: str):
        self.schema = schema
        self.conn = None
    
    def connect(self):
        if self.conn and not self.conn.closed:
            return
        try:
            self.conn = psycopg2.connect(
                host=os.getenv("SB_HOST"),
                port=os.getenv("SB_PORT", "5432"),
                dbname=os.getenv("SB_DBNAME", "postgres"),
                user=os.getenv("SB_USER", "postgres"),
                password=os.getenv("SB_PASSWORD"),
                options=f"-c search_path={self.schema}"
            )
            self.conn.autocommit = True
            # Automatically handle Python dicts as JSONB in PostgreSQL
            psycopg2.extras.register_default_jsonb(conn_or_curs=self.conn)
        except Exception as e:
            raise ConnectionError(f"Connection failed: {e}")

    def close(self):
        if self.conn:
            self.conn.close()

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def run(self, action: str, table: str, data: Optional[Dict] = None, filters: Optional[Dict] = None) -> Any:
        if not self.conn or self.conn.closed:
            self.connect()
        query_obj, params = self._build_query(action, table, data or {}, filters or {})

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            try:
                cur.execute(query_obj, params)
                if action in ['select', 'insert', 'update', 'delete'] and cur.description:
                    return cur.fetchall()
                return {"status": "success", "rows_affected": cur.rowcount}
            except Exception as e:
                raise e

    def execute_query(self, query: str, params: tuple = (), fetch_results: bool = True) -> Any:
        """
        Executes a raw SQL query.
        Matches the pattern provided in user reference.
        """
        if not self.conn or self.conn.closed:
            self.connect()
            
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            try:
                # If the query is a string, we might need to handle the schema manually
                # or rely on the search_path set during connect.
                # However, raw queries provided by user reference often have 
                # table names that should be qualified.
                cur.execute(query, params)
                if fetch_results and cur.description:
                    return cur.fetchall()
                return {"status": "success", "rows_affected": cur.rowcount}
            except Exception as e:
                raise e

    def _build_query(self, action: str, table: str, data: Dict, filters: Dict) -> Tuple[Any, list]:
        # Step 1: Secure the Table Name with Schema
        # Using sql.Identifier(schema, table) ensures "schema"."table" format
        table_id = sql.Identifier(self.schema, table)
        params = []
        where_part = sql.SQL("")
        
        if filters:
            conditions = []
            for col_name, value in filters.items():
                conditions.append(sql.SQL("{} = %s").format(sql.Identifier(col_name)))
                params.append(value)
            where_part = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions)

        if action == "select":
            query = sql.SQL("SELECT * FROM {}").format(table_id) + where_part
        elif action == "insert":
            columns = list(data.keys())
            values = [psycopg2.extras.Json(v) if isinstance(v, (dict, list)) else v for v in data.values()]
            placeholders = [sql.Placeholder()] * len(values)
            query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING *").format(
                table_id,
                sql.SQL(', ').join(map(sql.Identifier, columns)),
                sql.SQL(', ').join(placeholders)
            )
            params = values
        elif action == "update":
            if not filters: raise ValueError("Update requires filters")
            set_items = [sql.SQL("{} = %s").format(sql.Identifier(k)) for k in data.keys()]
            query = sql.SQL("UPDATE {} SET {}").format(table_id, sql.SQL(', ').join(set_items)) + where_part + sql.SQL(" RETURNING *")
            params = [psycopg2.extras.Json(v) if isinstance(v, (dict, list)) else v for v in data.values()] + params
        elif action == "delete":
            if not filters: raise ValueError("Delete requires filters")
            query = sql.SQL("DELETE FROM {}").format(table_id) + where_part + sql.SQL(" RETURNING *")
        else:
            raise ValueError(f"Unknown action: {action}")

        return query, params