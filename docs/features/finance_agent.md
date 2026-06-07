# Finance Agent & Graph Workflow

**[← Back to Main Architecture Overview](../main.md)**

## User Story
*As a Finance User, I want to interact with an AI assistant to quickly generate quotations, update company details, and track job statuses using natural language, so I don't have to navigate complex menus.*

## Description
The Finance Agent is the core LangGraph-based workflow that manages financial tasks. It handles user requests related to quotations, job lists, and company data through a conversational interface, intelligently routing tasks to specialized domain handlers.

## Layer & Hierarchy Structure
```text
backend/finance_agent/
├── domains/                     # Domain-specific logic and tools
│   ├── company/                 # Company CRUD operations
│   ├── job_list/                # Job tracking and management
│   └── quotation/               # Quotation generation and parsing
├── graph/                       # LangGraph definitions
│   ├── agent_registry.py        # Agent routing logic
│   └── finance_agent_flow.py    # Main graph workflow definition
├── models/                      # Pydantic data models
├── nodes/                       # Graph execution nodes
├── prompts/                     # LLM prompt templates
├── repository/                  # Database access layer
└── services/                    # Business logic services

frontend/src/features/finance-reconciliation/
└── components/
    └── reconcile-chat/          # Conversational UI components
```

## Backend References
- **Graph Definition:** [`backend/finance_agent/graph/finance_agent_flow.py`](../../backend/finance_agent/graph/finance_agent_flow.py)
  - `def finance_agent_flow(payload: dict) -> Dict[str, Any]:`
- **Agent Routing:** [`backend/finance_agent/graph/agent_registry.py`](../../backend/finance_agent/graph/agent_registry.py)
  - `def route_to_next_handler(state: FinanceAgentState):`
- **Domain Handlers:** [`backend/finance_agent/domains/`](../../backend/finance_agent/domains/)
  - `def quotation_crud_handler_node(state: FinanceAgentState):`
  - `def job_crud_handler_node(state: FinanceAgentState):`
  - `def company_crud_handler_node(state: FinanceAgentState):`

## Frontend References
- **Chat UI Panel:** [`frontend/src/features/finance-reconciliation/components/reconcile-chat/ReconcileChatPanel.tsx`](../../frontend/src/features/finance-reconciliation/components/reconcile-chat/ReconcileChatPanel.tsx)
  - `export function ReconcileChatPanel({ embedded = false, onClose }: ReconcileChatPanelProps)`
- **Message Bubbles:** [`frontend/src/features/finance-reconciliation/components/reconcile-chat/ChatMessageBubble.tsx`](../../frontend/src/features/finance-reconciliation/components/reconcile-chat/ChatMessageBubble.tsx)
  - `export function ChatMessageBubble({ message }: ChatMessageBubbleProps)`

---
*See also:*
- [Document Template Parser & Engine](document_template_parser.md)
- [Finance Reconciliation Engine](reconcile_engine.md)