# Info Extractor Node Architecture

## Overview

This document describes the architecture for a dedicated **Info Extractor Node** that handles all information extraction and validation logic centrally, enabling multi-turn clarification loops for missing fields.

---

## 🏗️ Architecture: Dedicated Info Extractor Node

### Flow Diagram

```
┌─────────────────┐
│ intent_analyzer │ Identifies: ["create job"]
└────────┬────────┘
         ↓
┌─────────────────┐
│ info_extractor  │ ← NEW NODE
│  1. Look up     │   intent "create job" → needs [job_title, company_name]
│     required    │
│     fields by   │
│     intent      │
│  2. Extract     │   Extract from user_input + messages
│     from input  │
│  3. Validate    │   Extracted: {job_title: "ABC"}
│                 │   Missing: [company_name]
│  4. Set flags   │   → human_clarification_flag = True
└────────┬────────┘
         ↓
┌─────────────────┐
│   clarifier     │ "I need: • Company name"
│  (interrupt)    │
└────────┬────────┘
         ↓
    User: "Company is XYZ"
         ↓
┌─────────────────┐
│ info_extractor  │ ← Loops back
│  Re-extract     │   New: {company_name: "XYZ"}
│  with merged    │   Merge: {job_title: "ABC", company_name: "XYZ"}
│  data           │   Missing: [] ✅
│                 │   → human_clarification_flag = False
└────────┬────────┘
         ↓
┌─────────────────┐
│    planner      │ Plans next_handlers
└────────┬────────┘
         ↓
┌─────────────────┐
│  job_handler    │ Executes with COMPLETE data
│  (just execute, │ No validation needed - already done!
│   no validation)│
└─────────────────┘
```

---

## 🎯 Key Principles

### 1. **Single Responsibility**
- `info_extractor` owns ALL extraction and validation logic
- Handlers only execute operations with complete data
- Intent analyzer only identifies user intent

### 2. **Intent-Driven Field Mapping**
- Each intent maps to specific required fields
- Fields are looked up automatically based on detected intents
- Easy to extend by adding new intent → field mappings

### 3. **Multi-Turn Clarification Loop**
- Extraction happens on EVERY user turn
- Previously extracted info is merged with new info
- Loop continues until all required fields are present

### 4. **State Accumulation**
- `extracted_info` persists across turns
- New extractions merge with existing data
- State is cleared after successful handler execution

---

## 📦 State Schema Changes

### Required State Fields

```python
class FinanceAgentState(BaseModel):
    user_input: Optional[str] = None
    agent_type: Optional[str] = None

    # Planning/routing
    intents: Optional[list[str]] = None
    next_handlers: Optional[list[str]] = None
    index: int = 0
    job_type: Optional[str] = None

    # ✨ NEW: Multi-turn clarification tracking
    extracted_info: Optional[dict] = None       # Accumulated extracted data
    missing_fields: Optional[list[str]] = None  # What's still needed

    # Existing
    validation_passed: bool = False
    final_response: Optional[str] = None
    human_clarification_flag: bool = False
    handler_results: Optional[list[dict]] = None
    messages: Optional[Annotated[list, add_messages]] = None
```

### State Field Descriptions

| Field | Type | Purpose |
|-------|------|---------|
| `extracted_info` | `dict` | Accumulates all extracted field values across turns |
| `missing_fields` | `list[str]` | List of field keys still needed for completion |
| `human_clarification_flag` | `bool` | Triggers routing to clarifier when True |

---

## 🗂️ File Structure

```
app/finance_agent/
├── config/
│   └── intent_field_mapping.py      # NEW: Intent → Fields mapping
├── agent_config/
│   ├── FinanceAgentState.py         # UPDATED: Add new fields
│   └── agent_registry.py            # UPDATED: Add info_extractor node
├── info_extractor.py                # NEW: Info extraction node
├── clarifier.py                     # UPDATED: Simplified clarifier
├── intent_analyzer.py               # EXISTING: No changes
├── planner.py                       # EXISTING: No changes
└── [handlers]/
    ├── job_crud_handler.py          # SIMPLIFIED: Remove validation
    └── quotation_crud_handler.py    # SIMPLIFIED: Remove validation
```

---

## 💻 Implementation Details

### 1. Intent → Field Mapping Configuration

**File:** `app/finance_agent/config/intent_field_mapping.py`

This configuration file defines:
- Which fields are required for each intent
- Extraction instructions for each field (for LLM)
- Display names for user-facing messages

```python
"""
Maps intents to their required fields.
Used by info_extractor to know what to extract/validate.
"""

# Intent → Required Fields
INTENT_REQUIRED_FIELDS = {
    "create job": ["job_title", "company_name"],
    "issue quotation": ["project_reference", "quotation_items"],
    "issue invoice": ["invoice_amount", "client_name", "invoice_date"],
    "issue receipt": ["receipt_amount", "client_name", "receipt_date"],
    "hr employee management": ["employee_name", "employee_id", "department"],
}

# Field → Extraction Prompt Instructions
FIELD_EXTRACTION_INSTRUCTIONS = {
    "job_title": "The name or title of the job/project/work order",
    "company_name": "The name of the company or client",
    "project_reference": "The project name, job number, or reference ID",
    "quotation_items": "List of items/services with descriptions, quantities, and prices",
    "invoice_amount": "The total invoice amount",
    "client_name": "The client or customer name",
    "invoice_date": "The invoice date",
    "receipt_amount": "The receipt amount",
    "receipt_date": "The receipt date",
    "employee_name": "The employee's full name",
    "employee_id": "The employee ID number",
    "department": "The department name",
}

# Field → User-Friendly Display Names
FIELD_DISPLAY_NAMES = {
    "job_title": "Job/Project title",
    "company_name": "Company/Client name",
    "project_reference": "Project/Job reference",
    "quotation_items": "Quotation items (description, quantity, price)",
    "invoice_amount": "Invoice amount",
    "client_name": "Client name",
    "invoice_date": "Invoice date",
    "receipt_amount": "Receipt amount",
    "receipt_date": "Receipt date",
    "employee_name": "Employee name",
    "employee_id": "Employee ID",
    "department": "Department",
}

def get_required_fields_for_intents(intents: list[str]) -> list[str]:
    """
    Get all required fields for given intents.

    Args:
        intents: List of intent names

    Returns:
        Combined list of required fields (no duplicates)

    Example:
        >>> get_required_fields_for_intents(["create job"])
        ["job_title", "company_name"]
    """
    all_fields = set()
    for intent in intents:
        fields = INTENT_REQUIRED_FIELDS.get(intent, [])
        all_fields.update(fields)
    return list(all_fields)
```

**Key Features:**
- **Easy to extend**: Add new intent? Just add to `INTENT_REQUIRED_FIELDS`
- **Centralized**: All field definitions in one place
- **Type-safe**: Returns lists of strings for validation

---

### 2. Info Extractor Node

**File:** `app/finance_agent/info_extractor.py`

The core extraction and validation logic.

#### Extraction Prompt Template

```python
INFO_EXTRACTION_PROMPT = """
You are an information extraction assistant. Extract the requested information from the conversation history and current user input.

Conversation History:
{conversation_history}

Current User Input:
{user_input}

Fields to Extract:
{field_instructions}

IMPORTANT:
- Extract ALL mentioned fields from the ENTIRE conversation history, not just current input
- If a field was mentioned in previous messages, include it
- Only return null for fields that are truly not mentioned anywhere
- Be thorough - check all messages for relevant information

Extract the information and return it in the specified schema.
"""
```

#### Dynamic Schema Generation

```python
def build_extraction_schema(required_fields: list[str]) -> type[BaseModel]:
    """
    Dynamically build a Pydantic model for extraction based on required fields.

    Args:
        required_fields: List of field names to extract

    Returns:
        Pydantic model class for extraction
    """
    field_definitions = {
        field_name: (Optional[str], None)
        for field_name in required_fields
    }

    ExtractedInfo = create_model(
        'ExtractedInfo',
        **field_definitions
    )

    return ExtractedInfo
```

**Why dynamic schemas?**
- Different intents need different fields
- Avoids creating separate schemas for each intent
- Pydantic validates the LLM output automatically

#### Core Extraction Logic

```python
def extract_info(user_input: str, messages: list, required_fields: list[str]) -> dict:
    """
    Extract required fields from conversation.

    Args:
        user_input: Current user input
        messages: Conversation history
        required_fields: Fields to extract

    Returns:
        Dict of extracted values (only non-null values)
    """
    # Format conversation history
    history_lines = []
    for msg in (messages or []):
        role = msg.get('type', 'unknown')
        content = msg.get('content', '')
        history_lines.append(f"{role}: {content}")
    conversation_history = "\n".join(history_lines) if history_lines else "(No previous messages)"

    # Build field instructions
    field_instruction_lines = []
    for field in required_fields:
        instruction = FIELD_EXTRACTION_INSTRUCTIONS.get(field, field)
        field_instruction_lines.append(f"- {field}: {instruction}")
    field_instructions = "\n".join(field_instruction_lines)

    # Build prompt
    prompt = INFO_EXTRACTION_PROMPT.format(
        conversation_history=conversation_history,
        user_input=user_input,
        field_instructions=field_instructions
    )

    # Create dynamic schema and extract
    ExtractionSchema = build_extraction_schema(required_fields)
    result = invoke_openai_llm(prompt, ExtractionSchema)

    # Convert to dict, filter out None values
    extracted = {k: v for k, v in result.dict().items() if v is not None}

    return extracted
```

#### Merge Logic

```python
def merge_extracted_info(existing: dict, new: dict) -> dict:
    """Merge new info with existing, preferring new values."""
    merged = (existing or {}).copy()
    merged.update(new)  # New values overwrite old
    return merged
```

**Merge behavior:**
- Preserves all previously extracted fields
- New values overwrite old values (allows corrections)
- Empty existing dict handled gracefully

#### Validation Logic

```python
def validate_required_fields(extracted: dict, required: list[str]) -> list[str]:
    """Return list of missing required fields."""
    missing = [f for f in required if not extracted.get(f)]
    return missing
```

#### Main Node Function

```python
def info_extractor_node(state: FinanceAgentState):
    """
    Extract and validate required information based on intents.

    Flow:
    1. Determine required fields from intents
    2. Extract from user input + conversation history
    3. Merge with previously extracted info
    4. Validate completeness
    5. If missing → set clarification flag
    6. If complete → clear clarification flag
    """
    print("[INVOKE][info_extractor_node]")
    print(f"  Intents: {state.intents}")

    # ==========================================
    # STEP 1: Determine required fields
    # ==========================================
    required_fields = get_required_fields_for_intents(state.intents or [])
    print(f"  Required fields: {required_fields}")

    if not required_fields:
        # No fields required (e.g., simple queries)
        print("  No fields required - skipping extraction")
        return {
            "human_clarification_flag": False,
            "extracted_info": None,
            "missing_fields": None,
        }

    # ==========================================
    # STEP 2: Extract from current input
    # ==========================================
    newly_extracted = extract_info(
        user_input=state.user_input,
        messages=state.messages,
        required_fields=required_fields
    )
    print(f"  Newly extracted: {newly_extracted}")

    # ==========================================
    # STEP 3: Merge with previous extraction
    # ==========================================
    accumulated = merge_extracted_info(state.extracted_info, newly_extracted)
    print(f"  Accumulated: {accumulated}")

    # ==========================================
    # STEP 4: Validate completeness
    # ==========================================
    missing_fields = validate_required_fields(accumulated, required_fields)
    print(f"  Missing fields: {missing_fields}")

    if missing_fields:
        # Incomplete - need clarification
        print("  ❌ Incomplete - routing to clarifier")
        return {
            "human_clarification_flag": True,
            "missing_fields": missing_fields,
            "extracted_info": accumulated,
        }

    # Complete - proceed to handlers
    print("  ✅ Complete - proceeding to planner")
    return {
        "human_clarification_flag": False,
        "missing_fields": None,
        "extracted_info": accumulated,
    }
```

**Step-by-step breakdown:**

1. **Determine required fields** - Look up what fields the detected intent(s) need
2. **Extract** - Use LLM to extract fields from conversation history + current input
3. **Merge** - Combine newly extracted with previously stored info
4. **Validate** - Check if all required fields are present
5. **Route** - Set flags to either clarify or proceed

---

### 3. Clarifier Node

**File:** `app/finance_agent/clarifier.py`

Simplified clarifier that just formats and sends messages.

```python
from app.finance_agent.state.FinanceAgentState import FinanceAgentState
from app.finance_agent.config.intent_field_mapping import FIELD_DISPLAY_NAMES
from langgraph.types import interrupt

def build_clarification_message(
    missing_fields: list[str],
    already_provided: dict = None
) -> str:
    """
    Build clarification message for missing fields.

    Args:
        missing_fields: List of missing field keys
        already_provided: Dict of already extracted fields

    Returns:
        Formatted message
    """
    # Show what we already have (if any)
    if already_provided and len(already_provided) > 0:
        provided_lines = [
            f"✓ {FIELD_DISPLAY_NAMES.get(k, k)}: {v}"
            for k, v in already_provided.items()
        ]
        provided_text = "\n".join(provided_lines)

        message = f"Great! I have:\n{provided_text}\n\n"
    else:
        message = ""

    # Show what we still need
    missing_lines = [
        f"• {FIELD_DISPLAY_NAMES.get(f, f)}"
        for f in missing_fields
    ]
    missing_text = "\n".join(missing_lines)

    message += f"I still need the following information:\n{missing_text}\n\nPlease provide these details."

    return message

def clarifier_node(state: FinanceAgentState):
    """
    Send clarification message and interrupt for user input.
    """
    print("[INVOKE][clarifier_node]")

    # Build message
    message = build_clarification_message(
        missing_fields=state.missing_fields,
        already_provided=state.extracted_info
    )

    print(f"  Message: {message}")

    # Interrupt and wait for user response
    return interrupt({"messages": message})
```

**Message Format:**

Initial request (nothing provided yet):
```
I still need the following information:
• Job/Project title
• Company/Client name

Please provide these details.
```

Partial completion (some fields provided):
```
Great! I have:
✓ Job/Project title: Building Inspection

I still need the following information:
• Company/Client name

Please provide these details.
```

---

### 4. Agent Registry Updates

**File:** `app/finance_agent/agent_config/agent_registry.py`

```python
from langgraph.constants import END
from app.finance_agent.nodes.intent_analyzer import intent_analyzer_node
from app.finance_agent.nodes.info_extractor import info_extractor_node  # NEW
from app.finance_agent.nodes.clarifier import clarifier_node
from app.finance_agent.nodes.planner import planner_node
from app.finance_agent.domains.job_list.job_crud_handler import job_crud_handler_node
from app.finance_agent.domains.quotation.quotation_crud_handler import quotation_crud_handler_node
from app.finance_agent.nodes.final_response_node import final_response_node

AGENT_NODES = {
    "intent_analyzer": intent_analyzer_node,
    "info_extractor": info_extractor_node,  # NEW
    "clarifier": clarifier_node,
    "planner": planner_node,
    "job_crud_handler": job_crud_handler_node,
    "quotation_crud_handler": quotation_crud_handler_node,
    "final_response_node": final_response_node,
}

STATIC_EDGES = [
    ("intent_analyzer", "info_extractor"),  # NEW: always extract after intents
    ("final_response_node", END),
]

CONDITIONAL_EDGES = [
    # After info_extractor: check if clarification needed
    {
        "source": "info_extractor",
        "path": lambda state: "clarifier" if state.human_clarification_flag else "planner",
        "path_map": {
            "clarifier": "clarifier",
            "planner": "planner",
        }
    },
    # After clarifier: loop back to info_extractor
    {
        "source": "clarifier",
        "path": lambda state: "info_extractor",
        "path_map": {
            "info_extractor": "info_extractor",
        }
    },
    # Planner routes to handlers
    {
        "source": "planner",
        "path": lambda state: route_to_next_handler(state),
        "path_map": {
            "job_crud_handler": "job_crud_handler",
            "quotation_crud_handler": "quotation_crud_handler",
            "final_response_node": "final_response_node"
        }
    },
    # Handler routing (existing logic)
    # ... rest of handler conditional edges
]

def route_to_next_handler(state):
    """Route to next handler in sequence."""
    if not state.next_handlers or state.index >= len(state.next_handlers):
        return "final_response_node"

    next_handler = state.next_handlers[state.index]
    print(f"  Routing to: {next_handler}")
    return next_handler
```

**Key routing changes:**

1. **Static edge added**: `intent_analyzer` → `info_extractor` (always extract)
2. **New conditional edge**: `info_extractor` → `clarifier` or `planner` (based on flag)
3. **Clarifier loops back**: `clarifier` → `info_extractor` (accumulate more info)

---

### 5. Simplified Handlers

**File:** `app/finance_agent/job_list/job_crud_handler.py`

Handlers become much simpler - just execute with complete data!

```python
from app.finance_agent.state.FinanceAgentState import FinanceAgentState
from app.finance_agent.domains.job_list.job_crud_tools import job_crud_tools
from app.finance_agent.services.invoke_react_agent import invoke_react_agent

def job_crud_handler_node(state: FinanceAgentState):
    """
    Execute job creation with COMPLETE data.
    No validation needed - info_extractor already validated.
    """
    print("[HANDLER_INVOKE][job_crud_handler_node]")

    # Get complete extracted info
    info = state.extracted_info
    print(f"  Extracted info: {info}")

    # Build input for React agent
    enhanced_input = f"""
Create a job with the following information:
- Job Title: {info.get('job_title')}
- Company: {info.get('company_name')}
- Job Type: {state.job_type}
"""

    # Execute
    response = invoke_react_agent(
        tools=job_crud_tools,
        user_input=enhanced_input
    )

    # Return result
    return {
        "index": state.index + 1,
        "handler_result": response,
    }
```

**What changed:**
- ❌ **Removed**: Extraction logic
- ❌ **Removed**: Validation logic
- ❌ **Removed**: Missing field checking
- ✅ **Kept**: Pure execution logic

**Benefits:**
- Handlers are now 80% smaller
- Single responsibility: just execute
- No duplicate validation logic
- Easier to test and maintain

---

## 📊 Complete Flow Example

### Scenario: User creates a job incrementally

#### **Turn 1: Initial Request (Incomplete)**

```
User Input: "Create a job"

┌─────────────────────────────────────────┐
│ intent_analyzer                         │
│ ✓ Detected: ["create job"]            │
└──────────────┬──────────────────────────┘
               ↓
┌─────────────────────────────────────────┐
│ info_extractor                          │
│ → Required: [job_title, company_name]  │
│ → Extracted: {}                         │
│ → Missing: [job_title, company_name]   │
│ → Flag: human_clarification_flag=True  │
└──────────────┬──────────────────────────┘
               ↓
┌─────────────────────────────────────────┐
│ clarifier                               │
│ Message:                                │
│ "I still need:                          │
│  • Job/Project title                    │
│  • Company/Client name                  │
│  Please provide these details."         │
│ → INTERRUPT                             │
└─────────────────────────────────────────┘
```

#### **Turn 2: Partial Information**

```
User Input: "The job title is Building Inspection"

┌─────────────────────────────────────────┐
│ info_extractor                          │
│ → Required: [job_title, company_name]  │
│ → Newly extracted: {                    │
│     job_title: "Building Inspection"    │
│   }                                     │
│ → Merge with previous: {}               │
│ → Accumulated: {                        │
│     job_title: "Building Inspection"    │
│   }                                     │
│ → Missing: [company_name]               │
│ → Flag: human_clarification_flag=True  │
└──────────────┬──────────────────────────┘
               ↓
┌─────────────────────────────────────────┐
│ clarifier                               │
│ Message:                                │
│ "Great! I have:                         │
│  ✓ Job/Project title: Building...      │
│                                         │
│  I still need:                          │
│  • Company/Client name                  │
│  Please provide these details."         │
│ → INTERRUPT                             │
└─────────────────────────────────────────┘
```

#### **Turn 3: Complete Information**

```
User Input: "Company is Golden Dragon Hotel"

┌─────────────────────────────────────────┐
│ info_extractor                          │
│ → Required: [job_title, company_name]  │
│ → Newly extracted: {                    │
│     company_name: "Golden Dragon Hotel" │
│   }                                     │
│ → Merge with previous: {                │
│     job_title: "Building Inspection"    │
│   }                                     │
│ → Accumulated: {                        │
│     job_title: "Building Inspection",   │
│     company_name: "Golden Dragon Hotel" │
│   }                                     │
│ → Missing: []                           │
│ → Flag: human_clarification_flag=False │
└──────────────┬──────────────────────────┘
               ↓
┌─────────────────────────────────────────┐
│ planner                                 │
│ → Plans: next_handlers=[job_handler]   │
└──────────────┬──────────────────────────┘
               ↓
┌─────────────────────────────────────────┐
│ job_crud_handler                        │
│ → Uses extracted_info:                  │
│   {                                     │
│     job_title: "Building Inspection",   │
│     company_name: "Golden Dragon Hotel" │
│   }                                     │
│ → Creates job with React agent         │
│ ✅ SUCCESS                              │
└─────────────────────────────────────────┘
```

---

## ✅ Benefits Summary

### **Architectural Benefits**

| Benefit | Description |
|---------|-------------|
| **Single Responsibility** | Each node has one clear purpose |
| **Separation of Concerns** | Extraction ≠ Validation ≠ Execution |
| **Reusability** | One extractor works for ALL intents |
| **Maintainability** | Change field requirements in ONE place |
| **Testability** | Easy to unit test each component |

### **Developer Experience**

| Benefit | Description |
|---------|-------------|
| **Easy to Extend** | Add new intent? Update config file |
| **Less Code** | Handlers 80% smaller without validation |
| **Clear Flow** | Linear progression through nodes |
| **Better Debugging** | Extraction logic centralized |
| **Type Safety** | Pydantic schemas validate everything |

### **User Experience**

| Benefit | Description |
|---------|-------------|
| **Progressive Disclosure** | System remembers what user said |
| **Natural Conversation** | User can provide info gradually |
| **Clear Feedback** | Shows what's collected vs. needed |
| **Flexible Input** | Info can come in any order |
| **Error Recovery** | Can correct mistakes in next turn |

---

## 🔧 Extension Guide

### Adding a New Intent

**Step 1:** Add to intent field mapping

```python
# app/finance_agent/config/intent_field_mapping.py

INTENT_REQUIRED_FIELDS = {
    # ... existing intents
    "create invoice": ["invoice_number", "client_name", "amount", "due_date"],  # NEW
}
```

**Step 2:** Add field definitions

```python
FIELD_EXTRACTION_INSTRUCTIONS = {
    # ... existing fields
    "invoice_number": "The invoice number or ID",
    "due_date": "The invoice due date",
}

FIELD_DISPLAY_NAMES = {
    # ... existing fields
    "invoice_number": "Invoice number",
    "due_date": "Due date",
}
```

**Step 3:** Done! No code changes needed.

The info_extractor will automatically:
- Extract the new fields
- Validate completeness
- Handle multi-turn clarification

---

## 🧪 Testing Strategy

### Unit Tests

```python
# Test intent field mapping
def test_get_required_fields():
    fields = get_required_fields_for_intents(["create job"])
    assert fields == ["job_title", "company_name"]

# Test extraction merge
def test_merge_extracted_info():
    existing = {"job_title": "ABC"}
    new = {"company_name": "XYZ"}
    result = merge_extracted_info(existing, new)
    assert result == {"job_title": "ABC", "company_name": "XYZ"}

# Test validation
def test_validate_required_fields():
    extracted = {"job_title": "ABC"}
    required = ["job_title", "company_name"]
    missing = validate_required_fields(extracted, required)
    assert missing == ["company_name"]
```

### Integration Tests

```python
# Test multi-turn extraction loop
async def test_multi_turn_extraction():
    state = FinanceAgentState(
        user_input="Create a job",
        intents=["create job"],
        messages=[]
    )

    # Turn 1: Initial request
    result = info_extractor_node(state)
    assert result["human_clarification_flag"] == True
    assert "job_title" in result["missing_fields"]

    # Turn 2: Provide title
    state.user_input = "Title is Building Inspection"
    state.extracted_info = result["extracted_info"]
    result = info_extractor_node(state)
    assert result["human_clarification_flag"] == True
    assert "company_name" in result["missing_fields"]

    # Turn 3: Provide company
    state.user_input = "Company is Golden Hotel"
    state.extracted_info = result["extracted_info"]
    result = info_extractor_node(state)
    assert result["human_clarification_flag"] == False
    assert result["extracted_info"]["job_title"] == "Building Inspection"
    assert result["extracted_info"]["company_name"] == "Golden Hotel"
```

---

## 📝 Migration Checklist

- [ ] Create `config/intent_field_mapping.py` with all intent mappings
- [ ] Update `FinanceAgentState` to add new fields
- [ ] Create `info_extractor.py` node
- [ ] Update `clarifier.py` to use new message builder
- [ ] Update `agent_registry.py` with new edges
- [ ] Simplify all handlers (remove validation logic)
- [ ] Test multi-turn flows for each intent
- [ ] Update documentation
- [ ] Deploy and monitor

---

## 🚀 Future Enhancements

### Bilingual Support
- Add language detection to `build_clarification_message()`
- Extend `FIELD_DISPLAY_NAMES` with `zh` translations
- Auto-detect user language preference

### Field Dependencies
```python
FIELD_DEPENDENCIES = {
    "quotation_items": ["project_reference"],  # Need project first
}
```

### Optional Fields
```python
INTENT_OPTIONAL_FIELDS = {
    "create job": ["job_description", "deadline"],
}
```

### Smart Extraction
- Use conversation context to infer implicit fields
- Handle pronouns ("it", "that project")
- Support fuzzy matching for field values

---

## 📚 Related Documents

- [Main Flow Architecture](./main_flow_architecture.md)
- [State Management Guide](./state_management.md)
- [Handler Development Guide](./handler_development.md)
- [Testing Strategy](./testing_strategy.md)

---

**Document Version:** 1.0
**Last Updated:** 2026-01-13
**Author:** Architecture Team
