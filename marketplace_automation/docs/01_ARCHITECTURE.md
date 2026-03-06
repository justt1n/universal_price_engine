# Architecture Overview

## System Design

```
┌─────────────────────────────────────────────────────────────┐
│                        main.py                               │
│                     (Entry Point)                            │
├─────────────────────────────────────────────────────────────┤
│                    core/orchestrator.py                       │
│           (Main Loop, Batching, Platform Detection)          │
├──────────────────┬──────────────────────────────────────────┤
│ core/sheet_engine│ core/pricing_engine                       │
│ (Read/Write      │ (Price Formula, Compare Modes,            │
│  Google Sheets)  │  Significance Check)                      │
├──────────────────┼───────────────────┬──────────────────────┤
│ core/            │ core/             │                       │
│ competition_     │ log_formatter     │                       │
│ analyzer         │ (Log Strings)     │                       │
├──────────────────┴───────────────────┴──────────────────────┤
│              interfaces/marketplace_adapter.py               │
│                  (IMarketplaceAdapter ABC)                    │
├─────────────────────────────────────────────────────────────┤
│          adapters/   (Platform Implementations)              │
│          clients/    (HTTP/GraphQL Clients)                   │
│          auth/       (Token Management)                      │
└─────────────────────────────────────────────────────────────┘
```

## Module Descriptions

| Module | Purpose |
|--------|---------|
| `main.py` | Application entry point. Bootstraps all components, registers adapters, handles signals. |
| `core/orchestrator.py` | Infinite loop. Reads payloads, batches them, delegates to pricing engine, writes logs. |
| `core/sheet_engine.py` | All Google Sheets interaction: read rows, hydrate external values, batch-write logs. |
| `core/pricing_engine.py` | Stateless price calculator. Implements the formula, compare modes, significance check. |
| `core/competition_analyzer.py` | Filters competitors by blacklist, finds lowest valid offer. |
| `core/log_formatter.py` | Generates human-readable log strings for the sheet note column. |
| `interfaces/marketplace_adapter.py` | Abstract interface that all platform adapters must implement. |
| `models/standard_models.py` | Universal data contracts between core and adapters. |
| `models/sheet_models.py` | Sheet row ↔ Python model mapping with column-letter annotations. |
| `models/processing_models.py` | Output types from the pricing engine. |
| `clients/google_sheets_client.py` | Thin Google Sheets API v4 wrapper. |
| `clients/base_rest_client.py` | Async REST client with retry logic (base for adapter clients). |
| `auth/base_auth.py` | Auth handler interface for token/API key management. |
| `utils/config.py` | pydantic-settings configuration loader. |
| `utils/math_utils.py` | `round_up_to_n_decimals` ceiling function. |

## Key Design Principle

**The core never imports from adapters.** The dependency flows one way:

```
adapters → interfaces → core → models/utils
```

Adding a new platform requires ZERO changes to any file in `core/`.

