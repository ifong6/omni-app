# Omnigence Technical Design Document

**Status:** Draft | **Version:** 1.2 | **Last Updated:** 2026-06-01

Welcome to the Omnigence Technical Design Document. This documentation has been split into a main architecture overview and several sub-documents detailing specific core features.

## 1. Executive Summary

### Business Purpose & Vision
Omnigence is an intelligent, agent-driven platform designed to eliminate manual data entry and resolve financial discrepancies. By automating financial workflows, document parsing, and record reconciliation, Omnigence reduces operational overhead and increases accuracy for finance teams. 

**Target Personas:**
- **Finance Managers:** Need to reconcile accounts quickly, accurately, and with clear audit trails.
- **Operations / Data Clerks:** Need automated extraction from complex invoices and quotations to reduce manual typing.

---

## 2. High-Level Architecture

The system is built on a modern, decoupled stack:
- **Frontend:** React-based Single Page Application (SPA) utilizing a feature-sliced architecture. It provides rich interactive UI components, including conversational chat interfaces, live document previews, and reconciliation dashboards.
- **Backend:** Python/FastAPI backend that orchestrates complex workflows using LangGraph. It integrates with various LLMs (Claude, Gemini, Kimi, LlamaParse) for intelligent document processing, JSX repair, and agentic reasoning.

### High-Level System Flow
```mermaid
flowchart TD
    User([Finance User]) -->|Uploads Docs / Chats| UI[React Frontend]
    UI -->|API Requests| API[FastAPI Backend]
    
    API --> FA[Finance Agent Graph]
    API --> DTP[Document Template Parser]
    API --> RE[Reconcile Engine]
    
    FA <-->|Tools & State| Domains[(Domains: Quotation, Job, Company)]
    DTP <-->|Extract & Repair| LLMs{LLMs: Claude, Gemini, Kimi, LlamaParse}
    RE <-->|Match & Analyze| DB[(Database / Store)]
```

### Backend Hierarchy
```text
backend/
├── api/                     # Core API routes and controllers
├── feature/                 # Isolated feature modules
│   ├── document_template_parser/ # Template parsing & generation engine
│   ├── job_no_pattern_detector/  # Automated job number pattern recognition
│   ├── reconcile_engine/         # Financial record matching and analysis
│   └── voice-agent/              # Voice interaction capabilities
├── finance_agent/           # Core LangGraph agent for financial tasks
└── shared/                  # Shared utilities and constants
```

### Frontend Hierarchy
```text
frontend/
└── src/
    ├── auth/                # Authentication wrappers
    ├── components/          # Shared UI components (e.g., TemplatePreviewPanel)
    └── features/            # Feature-sliced frontend modules
        ├── finance-checker/
        └── finance-reconciliation/ # Main UI for chat, upload, and reconciliation
```

---

## 3. Core Features Documentation

For detailed technical specifications, layer hierarchies, and code references, please refer to the following sub-documents:

1. **[Finance Agent & Graph Workflow](features/finance_agent.md)**
   *The core LangGraph-based workflow managing financial tasks via a conversational interface.*
2. **[Document Template Parser & Engine](features/document_template_parser.md)**
   *The system for parsing, repairing, and rendering document templates using LLMs.*
3. **[Finance Reconciliation Engine](features/reconcile_engine.md)**
   *The engine responsible for matching and analyzing financial records.*
4. **[Voice Agent & Job Pattern Detection](features/secondary_features.md)**
   *Secondary features providing voice interactions and automated job numbering pattern detection.*