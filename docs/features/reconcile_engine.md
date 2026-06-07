# Finance Reconciliation Engine

**[← Back to Main Architecture Overview](../main.md)**

## User Story
*As a Finance Manager, I want the system to automatically match our internal ledger against uploaded bank statements and highlight discrepancies, so I can close the books faster.*

## Description
The engine responsible for matching, analyzing, and reconciling financial records across different data sources. It provides a structured pipeline from data ingestion to final reporting, visualized through a comprehensive dashboard that highlights matched, unmatched, and anomalous records.

## Layer & Hierarchy Structure
```text
backend/feature/reconcile_engine/
├── analyzers/                   # Deep analysis of matched/unmatched records
├── core/                        # Core reconciliation pipeline logic
├── ingestion_layer/             # Data loading and normalization
├── interfaces/                  # Abstract base classes and protocols
├── matchers/                    # Algorithms for record matching
├── models/                      # Data structures for reconciliation state
├── reporters/                   # Output generation (JSON, Excel, etc.)
├── services/                    # Orchestration services
└── store/                       # State and result persistence

frontend/src/features/finance-reconciliation/
└── components/
    ├── reconcile/               # Dashboard and findings visualization
    └── reconcile-upload/        # File dropzones and upload management
```

## Backend References
- **Engine Core:** [`backend/feature/reconcile_engine/core/`](../../backend/feature/reconcile_engine/core/)
  - Contains the main pipeline execution logic for reconciliation jobs.
- **Matchers & Analyzers:** 
  - [`backend/feature/reconcile_engine/matchers/`](../../backend/feature/reconcile_engine/matchers/)
  - [`backend/feature/reconcile_engine/analyzers/`](../../backend/feature/reconcile_engine/analyzers/)

## Frontend References
- **Reconcile Dashboard:** [`frontend/src/features/finance-reconciliation/components/reconcile/ReconcileRunPanel.tsx`](../../frontend/src/features/finance-reconciliation/components/reconcile/ReconcileRunPanel.tsx)
  - `export function ReconcileRunPanel()`
- **Findings/Results:** [`frontend/src/features/finance-reconciliation/components/reconcile/ReconcileFindings.tsx`](../../frontend/src/features/finance-reconciliation/components/reconcile/ReconcileFindings.tsx)
  - `export function ReconcileFindings({ job }: ReconcileFindingsProps)`
- **File Upload:** [`frontend/src/features/finance-reconciliation/components/reconcile-upload/ReconcileFileUpload.tsx`](../../frontend/src/features/finance-reconciliation/components/reconcile-upload/ReconcileFileUpload.tsx)
  - `export function ReconcileFileUpload()`

---
*See also:*
- [Finance Agent & Graph Workflow](finance_agent.md)
- [Document Template Parser & Engine](document_template_parser.md)