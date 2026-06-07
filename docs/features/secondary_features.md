# Voice Agent & Job Pattern Detection

**[← Back to Main Architecture Overview](../main.md)**

## User Story
*As a user on the go, I want to dictate commands to the system. Additionally, I want the system to automatically figure out our company's unique job numbering formats without manual configuration.*

## Description
These secondary features enhance the platform's capabilities by providing voice interaction interfaces (speech-to-text and text-to-speech) and automated detection of job numbering patterns from historical data to ensure newly generated records follow company conventions.

## Layer & Hierarchy Structure
```text
backend/feature/
├── job_no_pattern_detector/     # Pattern recognition module
│   └── services/                # Detection algorithms and logic
└── voice-agent/                 # Voice interaction module
    ├── config/                  # Voice agent configuration
    ├── core/                    # Core voice processing logic
    ├── tests/                   # Unit and integration tests
    ├── tools/                   # Voice-specific agent tools
    └── voice/                   # Audio processing and synthesis
```

## Backend References
- **Voice Agent Core:** [`backend/feature/voice-agent/core/`](../../backend/feature/voice-agent/core/)
  - Contains the graph and execution logic for voice-based interactions.
- **Pattern Detector Services:** [`backend/feature/job_no_pattern_detector/services/`](../../backend/feature/job_no_pattern_detector/services/)
  - Contains logic for analyzing historical job numbers and extracting sequence patterns.

---
*See also:*
- [Finance Agent & Graph Workflow](finance_agent.md)
- [Document Template Parser & Engine](document_template_parser.md)