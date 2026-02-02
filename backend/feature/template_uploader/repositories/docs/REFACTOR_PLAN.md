# Repository Layer Refactoring Plan

## Overview

Refactor the repository layer from standalone functions to a class-based Repository Pattern for better connection management, testability, and code organization.

---

## Current Structure (Functions)

```
backend/repositories/
├── __init__.py              # Exports standalone functions
├── repo_client.py           # SupabaseDB class (DB client)
├── template_repo.py         # Standalone functions
└── template_repo_timson.py  # Alternative implementation (keep, ignore)
```

### Current Usage (template_service.py)

```python
from repositories.template_repo import (
    create_template_from_structure,
    get_templates_by_user,
    get_template_with_fields,
    delete_template,
    find_matching_template,
)

# Each function call creates a NEW SupabaseDB connection
template = create_template_from_structure(...)
templates = get_templates_by_user(...)
```

---

## Proposed Structure (Class-Based)

```
backend/repositories/
├── __init__.py              # Exports TemplateRepository class + SupabaseDB
├── repo_client.py           # SupabaseDB class (no changes)
├── template_repo.py         # TemplateRepository class (refactored)
└── template_repo_timson.py  # Keep as-is (ignored)
```

---

## File Changes Overview

### 1. `template_repo.py` - Convert to Class

**BEFORE (standalone functions):**

```python
def create_template(user_id, ...) -> Dict
def add_template_fields(template_id, fields) -> List[Dict]
def get_template(template_id) -> Optional[Dict]
def get_template_with_fields(template_id) -> Optional[Dict]
def get_templates_by_user(user_id, ...) -> List[Dict]
def delete_template(template_id) -> bool
def update_template(template_id, ...) -> Optional[Dict]
def create_template_from_structure(user_id, structure, ...) -> Dict
def find_matching_template(user_id, ...) -> Optional[Dict]
```

**AFTER (class methods):**

```python
class TemplateRepository:
    def __init__(self, db: SupabaseDB):
        self.db = db

    # Template CRUD
    def create(self, user_id, ...) -> Dict
    def get(self, template_id) -> Optional[Dict]
    def get_with_fields(self, template_id) -> Optional[Dict]
    def get_by_user(self, user_id, ...) -> List[Dict]
    def update(self, template_id, ...) -> Optional[Dict]
    def delete(self, template_id) -> bool

    # Field operations
    def add_fields(self, template_id, fields) -> List[Dict]

    # High-level operations
    def create_from_structure(self, user_id, structure, ...) -> Dict
    def find_matching(self, user_id, ...) -> Optional[Dict]
```

**Key changes:**

- All functions become methods of `TemplateRepository` class
- DB connection is injected via constructor (not created per call)
- Method names simplified (e.g., `get_template_with_fields` → `get_with_fields`)
- Validators remain as module-level helper functions

---

### 2. `__init__.py` - Update Exports

**BEFORE:**

```python
from .template_repo import (
    create_template,
    get_template,
    get_template_with_fields,
    get_templates_by_user,
    get_templates_by_company,
    delete_template,
    update_template,
    create_template_from_structure,
    find_matching_template,
    add_template_fields,
    TemplateRepositoryError,
    ValidationError,
)
```

**AFTER:**

```python
from .repo_client import SupabaseDB
from .template_repo import (
    TemplateRepository,
    TemplateRepositoryError,
    ValidationError,
)

__all__ = [
    "SupabaseDB",
    "TemplateRepository",
    "TemplateRepositoryError",
    "ValidationError",
]
```

---

### 3. `template_service.py` - Update Usage

**BEFORE:**

```python
from repositories.template_repo import (
    create_template_from_structure,
    get_templates_by_user,
    get_template_with_fields,
    delete_template,
    find_matching_template,
)

def extract_template_usecase(...):
    structure = extract_template_structure(pdf_path, doc_type=doc_type)
    template = create_template_from_structure(
        user_id=user_id,
        structure=structure,
        name=template_name,
        service_line=service_line,
    )
    return {"success": True, "template": template}, 200
```

**AFTER:**

```python
import os
from repositories import SupabaseDB, TemplateRepository

# Initialize repository (module-level singleton)
_db = SupabaseDB(schema=os.getenv("TPL_SCHEMA").strip())
_tplt_repo = TemplateRepository(_db)

def extract_template_usecase(...):
    structure = extract_template_structure(pdf_path, doc_type=doc_type)
    template = _tplt_repo.create_from_structure(
        user_id=user_id,
        structure=structure,
        name=template_name,
        service_line=service_line,
    )
    return {"success": True, "template": template}, 200
```

---

## Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────┐
│                      template_service.py                          │
│                                                                   │
│  _db = SupabaseDB(schema="...")                                  │
│  _tplt_repo = TemplateRepository(_db)                        │
│                                                                   │
│  def extract_template_usecase():                                 │
│      _tplt_repo.create_from_structure(...)                   │
│                                                                   │
│  def list_templates_usecase():                                   │
│      _tplt_repo.get_by_user(...)                             │
│                                                                   │
└───────────────────────────┬──────────────────────────────────────┘
                            │ uses
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│                    TemplateRepository                             │
│                    (template_repo.py)                             │
│                                                                   │
│  class TemplateRepository:                                       │
│      def __init__(self, db: SupabaseDB):                         │
│          self.db = db                                            │
│                                                                   │
│      def create(...)           ──┐                               │
│      def get(...)                │                               │
│      def get_with_fields(...)    │                               │
│      def get_by_user(...)        ├──▶ self.db.run(...)           │
│      def update(...)             │                               │
│      def delete(...)             │                               │
│      def add_fields(...)       ──┘                               │
│      def create_from_structure(...)                              │
│      def find_matching(...)                                      │
│                                                                   │
└───────────────────────────┬──────────────────────────────────────┘
                            │ uses
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│                       SupabaseDB                                  │
│                    (repo_client.py)                               │
│                                                                   │
│  class SupabaseDB:                                               │
│      def __init__(self, schema: str)                             │
│      def connect()                                                │
│      def close()                                                  │
│      def run(action, table, data, filters)                       │
│                                                                   │
└───────────────────────────┬──────────────────────────────────────┘
                            │ connects
                            ▼
                    ┌───────────────────┐
                    │    PostgreSQL     │
                    │    (Supabase)     │
                    └───────────────────┘
```

---

## Method Mapping (Old → New)

| Old Function Name                     | New Method Name                        |
| ------------------------------------- | -------------------------------------- |
| `create_template(...)`                | `tplt_repo.create(...)`                |
| `get_template(id)`                    | `tplt_repo.get(id)`                    |
| `get_template_with_fields(id)`        | `tplt_repo.get_with_fields(id)`        |
| `get_templates_by_user(...)`          | `tplt_repo.get_by_user(...)`           |
| `update_template(...)`                | `tplt_repo.update(...)`                |
| `delete_template(id)`                 | `tplt_repo.delete(id)`                 |
| `add_template_fields(...)`            | `tplt_repo.add_fields(...)`            |
| `create_template_from_structure(...)` | `tplt_repo.create_from_structure(...)` |
| `find_matching_template(...)`         | `tplt_repo.find_matching(...)`         |

---

## Benefits

| Aspect         | Before (Functions)                      | After (Class)                         |
| -------------- | --------------------------------------- | ------------------------------------- |
| Connection     | New connection per function call        | Single connection reused              |
| Testing        | Hard to mock DB                         | Easy to inject mock DB                |
| State          | No shared state                         | Repository holds DB reference         |
| Naming         | Long names (`get_template_with_fields`) | Shorter (`tplt_repo.get_with_fields`) |
| Initialization | Implicit (env vars read each call)      | Explicit (pass DB to constructor)     |

---

## Files to Modify

1. **`backend/repositories/template_repo.py`** - Wrap functions in `TemplateRepository` class
2. **`backend/repositories/__init__.py`** - Export `TemplateRepository` and `SupabaseDB`
3. **`backend/services/template_service.py`** - Use `TemplateRepository` instance

---

## Status

- [ ] Approved by user
- [ ] `template_repo.py` refactored
- [ ] `__init__.py` updated
- [ ] `template_service.py` updated
- [ ] Tested and verified
