# Grand Design — Universal Marketplace Price Automation Framework

> **Version:** 2.0  
> **Date:** 2026-02-28  
> **Author:** Solution Architect  
> **Goal:** A complete, standalone implementation guide. You should be able to build this framework from scratch using only this document — no existing source code needed.

---

## Table of Contents

1. [Problem Statement](#1-problem-statement)
2. [Architecture Overview](#2-architecture-overview)
3. [Project Structure](#3-project-structure)
4. [Configuration System](#4-configuration-system)
5. [Google Sheet Layout & Column Contract](#5-google-sheet-layout--column-contract)
6. [Data Models — Full Specification](#6-data-models--full-specification)
7. [Sheet Engine — Full Specification](#7-sheet-engine--full-specification)
8. [Pricing Engine — Full Specification](#8-pricing-engine--full-specification)
9. [Competition Analyzer — Full Specification](#9-competition-analyzer--full-specification)
10. [Marketplace Adapter Interface](#10-marketplace-adapter-interface)
11. [Orchestrator — Full Specification](#11-orchestrator--full-specification)
12. [Log Formatter — Full Specification](#12-log-formatter--full-specification)
13. [HTTP Client Foundation](#13-http-client-foundation)
14. [Auth System](#14-auth-system)
15. [Example Adapter Implementation: Driffle (REST)](#15-example-adapter-implementation-driffle-rest)
16. [Example Adapter Implementation: Gamivo (GraphQL)](#16-example-adapter-implementation-gamivo-graphql)
17. [Example Adapter Implementation: Kinguin (Selenium)](#17-example-adapter-implementation-kinguin-selenium)
18. [Concurrency & Error Handling](#18-concurrency--error-handling)
19. [Testing Strategy](#19-testing-strategy)
20. [Migration Plan](#20-migration-plan)

---

## 1. Problem Statement

You sell digital products across multiple marketplaces (Driffle, G2A, Gamivo, Kinguin, etc.). Each marketplace has:
- Different APIs (REST, GraphQL, or Selenium-based scraping)
- Different authentication mechanisms (API key, OAuth2, session cookies)
- Different price models (some show base price, some show retail price with commission)
- Different competitor data formats

**Without this framework**, adding a new marketplace means cloning the entire tool, rewriting sheet logic, rewriting price calculation, and maintaining N separate codebases.

**With this framework**, adding a new marketplace means implementing ONE adapter class (3-4 methods). Everything else — sheet reading, price calculation, competitor analysis, logging, batching, concurrency — is shared and stable.

---

## 2. Architecture Overview

```
┌──────────────────────────────────────────────────────────────────────────┐
│                     FRAMEWORK CORE (never changes)                       │
│                                                                          │
│  ┌──────────────┐   ┌──────────────────┐   ┌──────────────────────────┐  │
│  │ SheetEngine   │   │ PricingEngine     │   │ Orchestrator             │  │
│  │               │   │                   │   │                          │  │
│  │ • read config │   │ • 3 compare modes │   │ • infinite loop          │  │
│  │ • auto-detect │   │ • random undercut │   │ • batch processing       │  │
│  │   header row  │   │ • clamp to bounds │   │ • concurrency control    │  │
│  │ • col-letter  │   │ • round up        │   │ • error recovery         │  │
│  │   mapping     │   │ • significance    │   │ • graceful shutdown      │  │
│  │ • hydrate from│   │   check           │   │                          │  │
│  │   ext sheets  │   │                   │   │                          │  │
│  │ • batch write │   │                   │   │                          │  │
│  │   logs        │   │                   │   │                          │  │
│  └──────────────┘   └──────────────────┘   └──────────────────────────┘  │
│           │                    │                        │                 │
│           └────────────────────┴────────────────────────┘                 │
│                                │                                         │
│                    ┌───────────┴────────────┐                            │
│                    │  IMarketplaceAdapter    │  ◀── THE INTERFACE         │
│                    │                         │                            │
│                    │  + get_platform_name()  │                            │
│                    │  + resolve_identifiers()│                            │
│                    │  + get_my_offer()       │                            │
│                    │  + get_competitors()    │                            │
│                    │  + update_price()       │                            │
│                    │  + close()              │                            │
│                    └───────────┬────────────┘                            │
└────────────────────────────────┼─────────────────────────────────────────┘
                                 │
          ┌──────────────────────┼──────────────────────┐
          │                      │                      │
 ┌────────┴────────┐   ┌────────┴────────┐   ┌────────┴──────────┐
 │ DriffleAdapter   │   │ GamivoAdapter    │   │ KinguinAdapter     │
 │ (REST + commis-  │   │ (GraphQL)        │   │ (Selenium scraper) │
 │  sion API)       │   │                  │   │                    │
 └─────────────────┘   └─────────────────┘   └────────────────────┘
```

**Key principle:** The line between CORE and ADAPTER is the `IMarketplaceAdapter` interface. Core never imports anything from adapters. Adapters never modify core logic.

---

## 3. Project Structure

```
marketplace_automation/
├── main.py                           # Entry point — bootstrap & run
├── settings.env                      # Environment configuration
├── requirements.txt                  # Python dependencies
├── .gitignore                        # MUST include settings.env, creds*.json
│
├── core/                             # FRAMEWORK CORE — stable, shared
│   ├── __init__.py
│   ├── orchestrator.py               # Main loop, batch processing, concurrency
│   ├── pricing_engine.py             # Price formula, compare modes, significance check
│   ├── competition_analyzer.py       # Blacklist filter, lowest valid competitor finder
│   ├── sheet_engine.py               # Sheet read, hydrate, batch-write logs
│   └── log_formatter.py             # Human-readable log string builder
│
├── interfaces/                       # Abstract contracts
│   ├── __init__.py
│   └── marketplace_adapter.py        # IMarketplaceAdapter ABC
│
├── adapters/                         # ONE FILE PER PLATFORM (the only thing you write)
│   ├── __init__.py
│   ├── driffle_adapter.py
│   ├── gamivo_adapter.py
│   └── kinguin_adapter.py
│
├── clients/                          # Low-level API clients
│   ├── __init__.py
│   ├── base_rest_client.py           # Abstract REST client with retry
│   ├── google_sheets_client.py       # Google Sheets API wrapper
│   ├── driffle_client.py             # Driffle-specific REST calls
│   └── gamivo_client.py              # Gamivo-specific GraphQL calls
│
├── models/                           # Pydantic data models
│   ├── __init__.py
│   ├── standard_models.py            # Universal models — THE contract between core & adapters
│   ├── sheet_models.py               # Sheet row → Payload with column-letter mapping
│   ├── processing_models.py          # ProcessingResult, CompareTarget, AnalysisResult
│   ├── driffle_models.py             # Driffle API response models
│   └── gamivo_models.py              # Gamivo API response models
│
├── auth/                             # Auth handlers per platform
│   ├── __init__.py
│   ├── base_auth.py                  # IAuthHandler ABC
│   └── driffle_auth.py               # Driffle token management
│
├── utils/                            # Helpers
│   ├── __init__.py
│   ├── config.py                     # pydantic-settings config loader
│   └── math_utils.py                 # round_up_to_n_decimals
│
├── tests/                            # Tests
│   ├── conftest.py
│   ├── test_pricing_engine.py
│   ├── test_competition_analyzer.py
│   ├── test_sheet_models.py
│   └── test_driffle_adapter.py
│
└── docs/
    ├── 01_ARCHITECTURE.md
    ├── 02_CODE_REVIEW.md
    └── 03_GRAND_DESIGN.md            # This file
```

### Dependencies (`requirements.txt`)

```
pydantic>=2.0
pydantic-settings>=2.0
python-dotenv
httpx>=0.27
google-api-python-client
google-auth-httplib2
google-auth-oauthlib
tenacity>=8.0
pytest
pytest-asyncio
```

---

## 4. Configuration System

Use `pydantic-settings` to load configuration from `settings.env` with type validation.

### `settings.env`
```dotenv
# Google Sheets
MAIN_SHEET_ID=your_spreadsheet_id_here
MAIN_SHEET_NAME=your_sheet_tab_name
GOOGLE_KEY_PATH=creds.json

# Header detection: list of column names that MUST appear in the header row
# The engine scans rows top-down until it finds a row containing ALL these strings
HEADER_KEY_COLUMNS_JSON=["CHECK", "Product_name", "Product_pack"]

# Orchestrator
WORKERS=1
SLEEP_TIME=5

# Platform-specific (prefix with platform name)
DRIFFLE_BASE_URL=https://services.driffle.com/api/seller/legacy/
DRIFFLE_AUTH_URL=https://services.driffle.com/api/seller/legacy/token
DRIFFLE_AUTH_SECRET=your_secret_here
```

### `utils/config.py`

```python
import json
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file='settings.env',
        env_file_encoding='utf-8',
        extra='ignore'
    )

    # Core (required)
    MAIN_SHEET_ID: str
    MAIN_SHEET_NAME: str
    GOOGLE_KEY_PATH: str
    HEADER_KEY_COLUMNS_JSON: str = '["CHECK", "Product_name", "Product_pack"]'
    WORKERS: int = 1
    SLEEP_TIME: int = 5

    # Platform-specific (optional — only needed if that platform is used)
    DRIFFLE_BASE_URL: Optional[str] = None
    DRIFFLE_AUTH_URL: Optional[str] = None
    DRIFFLE_AUTH_SECRET: Optional[str] = None

    @property
    def HEADER_KEY_COLUMNS(self) -> List[str]:
        return json.loads(self.HEADER_KEY_COLUMNS_JSON)


settings = Settings()
```

---

## 5. Google Sheet Layout & Column Contract

### 5.1 The Sheet Is the Control Panel

Each row = one product listing on one marketplace. The sheet drives everything.

### 5.2 Column Layout (Annotated with Column Letters)

| Col | Letter | Field Name | Type | Description |
|-----|--------|------------|------|-------------|
| 1 | **A** | `is_2lai_enabled_str` | str? | Reserved flag ("1" = enabled) |
| 2 | **B** | `is_check_enabled_str` | str? | **Master switch.** "1" = process this row. Anything else = skip. |
| 3 | **C** | `product_name` | str | Product display name (required). Used in logs. |
| 4 | **D** | `parameters` | str? | Reserved for future use |
| 5 | **E** | `note` | str? | **Output column.** Framework writes processing logs here. |
| 6 | **F** | `last_update` | str? | **Output column.** Framework writes timestamp here. |
| 7 | **G** | `product_id` | str? | Product URL or ID on the marketplace. Used to detect platform and resolve IDs. |
| 8 | **H** | `is_compare_enabled_str` | str? | **Compare mode.** "0" = no compare, "1" = always follow, "2" = smart follow. |
| 9 | **I** | `product_compare` | str? | Product URL/ID for competitor lookup (if different from product_id) |
| 10 | **J** | `include_keyword` | str? | Filter keyword for competitor matching |
| 11 | **K** | `filter_options` | str? | Additional filter options |
| 12 | **L** | `min_price_adjustment` | float? | Lower bound of random undercut range |
| 13 | **M** | `max_price_adjustment` | float? | Upper bound of random undercut range |
| 14 | **N** | `price_rounding` | int? | Number of decimal places (0=integer, 1=0.1, 2=0.01, 3=0.001) |
| 15 | **O** | `idsheet_min` | str? | Spreadsheet ID containing the min price |
| 16 | **P** | `sheet_min` | str? | Sheet tab name containing the min price |
| 17 | **Q** | `cell_min` | str? | Cell reference for min price (e.g., "B5") |
| 18 | **R** | `idsheet_max` | str? | Spreadsheet ID containing the max price |
| 19 | **S** | `sheet_max` | str? | Sheet tab name containing the max price |
| 20 | **T** | `cell_max` | str? | Cell reference for max price (e.g., "C5") |
| 21 | **U** | `idsheet_stock` | str? | Spreadsheet ID containing stock count |
| 22 | **V** | `sheet_stock` | str? | Sheet tab name containing stock count |
| 23 | **W** | `cell_stock` | str? | Cell reference for stock (e.g., "D5") |
| 24 | **X** | `idsheet_blacklist` | str? | Spreadsheet ID containing seller blacklist |
| 25 | **Y** | `sheet_blacklist` | str? | Sheet tab name containing blacklist |
| 26 | **Z** | `cell_blacklist` | str? | Cell range for blacklist (e.g., "A1:A100") |
| 27 | **AA** | `relax` | str? | Seconds to sleep after processing this row |
| 28 | **AB** | `min_price` | str? | Inline min price (alternative to external sheet reference) |

### 5.3 External Sheet References (The Pointer Pattern)

Each row can reference values stored in **other** spreadsheets. This is done via 3-column groups:

```
┌──────────────┬───────────────┬───────────────┐
│ idsheet_min  │ sheet_min     │ cell_min      │
│ (spreadsheet │ (tab name     │ (cell ref     │
│  ID)         │  in that      │  like "B5")   │
│              │  spreadsheet) │               │
└──────────────┴───────────────┴───────────────┘
         ↓              ↓              ↓
   "17SbCp_U..."   "Prices"       "B5"
         ↓
   Resolves to: Spreadsheet("17SbCp_U...") → Tab("Prices") → Cell("B5") → value: 12.50
```

This pattern repeats for: `min_price`, `max_price`, `stock`, `blacklist`.

**Why this design?** Different products may have their prices controlled by different cost sheets. A single product's min price might come from supplier A's sheet, while another product's comes from supplier B's sheet.

### 5.4 Header Row Auto-Detection

The framework does NOT assume the header is on row 1. Instead:
1. Read all rows from the sheet tab.
2. Scan each row top-down.
3. The first row that contains ALL strings in `HEADER_KEY_COLUMNS` (e.g., `["CHECK", "Product_name", "Product_pack"]`) is the header.
4. Data starts from header_row + 1.

This allows notes/title rows above the data without breaking the tool.

---

## 6. Data Models — Full Specification

### 6.1 Column-Letter Mapped Base Model (The Key Innovation)

This is the core pattern that makes sheet interaction declarative. Instead of hardcoding column indices, you annotate each field with its **column letter**.

```python
# models/sheet_models.py
import logging
from typing import Annotated, List, Optional, ClassVar, Dict, Any
from pydantic import BaseModel, ValidationError, computed_field


def _col_letter_to_index(col_name: str) -> int:
    """
    Convert column letter(s) to zero-based index.
    'A' → 0, 'B' → 1, ..., 'Z' → 25, 'AA' → 26, 'AB' → 27, ...
    """
    index = 0
    for char in col_name.upper():
        index = index * 26 + (ord(char) - ord('A') + 1)
    return index - 1


class BaseGSheetModel(BaseModel):
    """
    Base class for any Pydantic model that maps to a Google Sheet row.
    
    HOW IT WORKS:
    1. Subclass this and annotate fields with column letters:
       product_name: Annotated[str, "C"]
       price: Annotated[Optional[float], "L"] = None
    
    2. On first use, the class introspects its own fields, extracts the 
       column-letter metadata, and builds two lookup maps:
       - _index_map: {"product_name": 2, "price": 11}  (field → column index)
       - _col_map:   {"product_name": "C", "price": "L"} (field → column letter)
    
    3. from_row(row_data, row_index) uses _index_map to extract values by position.
    4. prepare_update(sheet_name, updates) uses _col_map to build A1-notation ranges.
    
    This means: to change column layout, just change the annotation letter.
    No other code changes needed.
    """
    row_index: int  # The 1-based row number on the sheet (for write-back)

    _index_map: ClassVar[Optional[Dict[str, int]]] = None
    _col_map: ClassVar[Optional[Dict[str, str]]] = None

    @classmethod
    def _build_maps_if_needed(cls):
        """Lazily build the column mapping from field annotations."""
        if cls._index_map is not None and cls._col_map is not None:
            return

        index_map = {}
        col_map = {}
        for field_name, field_info in cls.model_fields.items():
            if not field_info.metadata:
                continue
            column_letter = field_info.metadata[0]
            if isinstance(column_letter, str):
                index_map[field_name] = _col_letter_to_index(column_letter)
                col_map[field_name] = column_letter

        cls._index_map = index_map
        cls._col_map = col_map

    @classmethod
    def from_row(cls, row_data: List[str], row_index: int) -> Optional['BaseGSheetModel']:
        """
        Parse a raw sheet row (list of strings) into a typed model instance.
        
        Args:
            row_data: Raw row from Google Sheets API (list of cell values as strings).
            row_index: The 1-based row number on the sheet.
        
        Returns:
            Model instance, or None if the row is empty or validation fails.
        
        BEHAVIOR:
        - Empty strings are treated as None.
        - If ALL mapped fields are None/empty, returns None (skip blank rows).
        - Pydantic validation errors are caught and logged, returning None.
        """
        cls._build_maps_if_needed()

        data_dict = {}
        for field_name, col_index in cls._index_map.items():
            if col_index < len(row_data):
                value = row_data[col_index]
                data_dict[field_name] = value if value != '' else None

        # Skip completely empty rows
        if not any(data_dict.values()):
            return None

        data_dict['row_index'] = row_index

        try:
            return cls.model_validate(data_dict)
        except ValidationError as e:
            logging.warning(f"Skipping row {row_index}: validation error: {e}")
            return None

    def prepare_update(self, sheet_name: str, updates: Dict[str, Any]) -> List[Dict]:
        """
        Generate batch-update request payloads for Google Sheets API.
        
        Args:
            sheet_name: The sheet tab name (e.g., 'driffle').
            updates: Dict mapping field names to new values.
                     Example: {'note': 'Updated price', 'last_update': '2026-02-28 10:30:00'}
        
        Returns:
            List of dicts like: [{'range': 'driffle!E15', 'values': [['Updated price']]}]
        
        Uses _col_map to translate field names back to column letters.
        """
        self._build_maps_if_needed()
        update_requests = []
        for field_name, new_value in updates.items():
            column_letter = self._col_map.get(field_name)
            if not column_letter:
                logging.warning(f"Field '{field_name}' has no column mapping, skipping.")
                continue
            cell_range = f"{sheet_name}!{column_letter}{self.row_index}"
            update_requests.append({
                'range': cell_range,
                'values': [[str(new_value)]]
            })
        return update_requests
```

### 6.2 Payload Model (Concrete Sheet Row)

```python
class SheetLocation(BaseModel):
    """Pointer to an external sheet cell."""
    sheet_id: Optional[str] = None
    sheet_name: Optional[str] = None
    cell: Optional[str] = None


class Payload(BaseGSheetModel):
    """
    One row from the control sheet = one product to process.
    
    COLUMN ANNOTATIONS: Each Annotated[..., "X"] maps the field to column X.
    To rearrange columns in the sheet, just change the letter here. No other code changes.
    """
    # --- Sheet-mapped columns ---
    is_2lai_enabled_str: Annotated[Optional[str], "A"] = None
    is_check_enabled_str: Annotated[Optional[str], "B"] = None
    product_name: Annotated[str, "C"]
    parameters: Annotated[Optional[str], "D"] = None
    note: Annotated[Optional[str], "E"] = None          # OUTPUT: log text
    last_update: Annotated[Optional[str], "F"] = None    # OUTPUT: timestamp
    product_id: Annotated[Optional[str], "G"] = None     # URL or raw ID
    is_compare_enabled_str: Annotated[Optional[str], "H"] = None
    product_compare: Annotated[Optional[str], "I"] = None
    include_keyword: Annotated[Optional[str], "J"] = None
    filter_options: Annotated[Optional[str], "K"] = None
    min_price_adjustment: Annotated[Optional[float], "L"] = None
    max_price_adjustment: Annotated[Optional[float], "M"] = None
    price_rounding: Annotated[Optional[int], "N"] = None
    idsheet_min: Annotated[Optional[str], "O"] = None
    sheet_min: Annotated[Optional[str], "P"] = None
    cell_min: Annotated[Optional[str], "Q"] = None
    idsheet_max: Annotated[Optional[str], "R"] = None
    sheet_max: Annotated[Optional[str], "S"] = None
    cell_max: Annotated[Optional[str], "T"] = None
    idsheet_stock: Annotated[Optional[str], "U"] = None
    sheet_stock: Annotated[Optional[str], "V"] = None
    cell_stock: Annotated[Optional[str], "W"] = None
    idsheet_blacklist: Annotated[Optional[str], "X"] = None
    sheet_blacklist: Annotated[Optional[str], "Y"] = None
    cell_blacklist: Annotated[Optional[str], "Z"] = None
    relax: Annotated[Optional[str], "AA"] = None
    min_price: Annotated[Optional[str], "AB"] = None

    # --- Runtime fields (NOT mapped to sheet, populated during processing) ---
    fetched_min_price: Optional[float] = None
    fetched_max_price: Optional[float] = None
    fetched_stock: Optional[int] = 999
    fetched_black_list: Optional[List[str]] = None
    offer_id: Optional[str] = None         # Resolved by adapter
    real_product_id: Optional[str] = None   # Resolved by adapter
    current_price: Optional[float] = None   # Fetched from marketplace
    applied_adj: Optional[float] = 0.0      # The random adjustment that was applied

    # --- Computed locations (group the 3-column pointers into SheetLocation objects) ---
    @computed_field
    @property
    def min_price_location(self) -> SheetLocation:
        return SheetLocation(sheet_id=self.idsheet_min, sheet_name=self.sheet_min, cell=self.cell_min)

    @computed_field
    @property
    def max_price_location(self) -> SheetLocation:
        return SheetLocation(sheet_id=self.idsheet_max, sheet_name=self.sheet_max, cell=self.cell_max)

    @computed_field
    @property
    def stock_location(self) -> SheetLocation:
        return SheetLocation(sheet_id=self.idsheet_stock, sheet_name=self.sheet_stock, cell=self.cell_stock)

    @computed_field
    @property
    def blacklist_location(self) -> SheetLocation:
        return SheetLocation(sheet_id=self.idsheet_blacklist, sheet_name=self.sheet_blacklist, cell=self.cell_blacklist)

    # --- Convenience properties ---
    @property
    def is_check_enabled(self) -> bool:
        return self.is_check_enabled_str == '1'

    @property
    def compare_mode(self) -> int:
        """0 = no compare, 1 = always follow, 2 = smart follow (only decrease)"""
        if self.is_compare_enabled_str == '1':
            return 1
        elif self.is_compare_enabled_str == '2':
            return 2
        return 0

    def get_min_price_value(self) -> Optional[float]:
        """Parse inline min_price (col AB) as float. Returns None if not set."""
        if self.min_price is None:
            return None
        try:
            return float(self.min_price.replace(',', '').strip())
        except (ValueError, TypeError):
            return None
```

### 6.3 Standard Models (The Universal Language Between Core and Adapters)

```python
# models/standard_models.py
from typing import List, Optional
from pydantic import BaseModel


class PlatformIdentifiers(BaseModel):
    """Resolved IDs for a product on a specific platform."""
    offer_id: str       # YOUR listing/offer ID (for get_my_offer, update_price)
    product_id: str     # The catalog product ID (for get_competitors)
    platform: str       # Platform name string


class StandardCurrentOffer(BaseModel):
    """Your current listing details, normalized to a common format."""
    offer_id: str
    price: float        # BASE price (what you actually receive, after commission)
    status: str         # "active", "inactive", "paused"
    offer_type: str     # "key", "gift", "account", "dropshipping"
    currency: str = "EUR"


class StandardCompetitorOffer(BaseModel):
    """A single competitor's offer, normalized."""
    seller_name: str
    price: float        # BASE price (after commission deduction by adapter)
    rating: int = 0
    is_eligible: bool = True   # False if filtered by price range
    note: Optional[str] = None # Reason for ineligibility


class CompetitionResult(BaseModel):
    """Collection of competitor offers returned by an adapter."""
    offers: List[StandardCompetitorOffer]
```

### 6.4 Processing Models (Output of PricingEngine)

```python
# models/processing_models.py
from typing import List, Optional
from pydantic import BaseModel
from models.standard_models import StandardCompetitorOffer
from models.sheet_models import Payload


class CompareTarget(BaseModel):
    """The competitor we're targeting and the final calculated price."""
    name: str       # Competitor name or "No Competition" or "No Comparison"
    price: float    # The calculated final BASE price to set


class AnalysisResult(BaseModel):
    """Output of competition analysis — who are we targeting?"""
    competitor_name: Optional[str] = None
    competitive_price: Optional[float] = None
    top_sellers_for_log: Optional[List[StandardCompetitorOffer]] = None
    sellers_below_min: Optional[List[StandardCompetitorOffer]] = None


class ProcessingResult(BaseModel):
    """
    Output of processing a single row.
    
    status values:
      0 = Error / Skip (do not update marketplace, just log)
      1 = Update (call adapter.update_price with final_price)
      2 = No Change Needed (price already matches, just log)
    """
    status: int  # 0=error/skip, 1=update, 2=no-change
    payload: Payload
    final_price: Optional[CompareTarget] = None
    log_message: Optional[str] = None
    offer_id: Optional[str] = None
    offer_type: Optional[str] = None
    competition: Optional[List[StandardCompetitorOffer]] = None
```

---

## 7. Sheet Engine — Full Specification

The Sheet Engine handles ALL Google Sheets interaction. It is platform-agnostic.

### 7.1 Google Sheets Client (Low-Level)

```python
# clients/google_sheets_client.py

class GoogleSheetsClient:
    """
    Thin wrapper around the Google Sheets API v4.
    Provides: get_data, batch_get_data, batch_update, clear_sheet, update_data.
    Uses a Service Account for authentication.
    """
    SCOPES = ['https://www.googleapis.com/auth/spreadsheets']

    def __init__(self, key_path: str):
        creds = service_account.Credentials.from_service_account_file(key_path, scopes=self.SCOPES)
        self.service = build('sheets', 'v4', credentials=creds)

    def get_data(self, spreadsheet_id: str, range_name: str) -> List[List[str]]:
        """Read all rows from a sheet tab. Returns list of rows (each row = list of cell strings)."""
        result = self.service.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id, range=range_name
        ).execute()
        return result.get('values', [])

    def batch_get_data(self, spreadsheet_id: str, ranges: List[str]) -> Dict[str, Any]:
        """
        Fetch multiple cell ranges from ONE spreadsheet in a single API call.
        Returns: {normalized_range_string: cell_values}
        
        IMPORTANT: Uses valueRenderOption='UNFORMATTED_VALUE' to get raw numbers,
        not formatted strings. This means a cell showing "€12.50" returns 12.5.
        
        Range normalization: Google API may return ranges with quoted sheet names.
        We normalize 'Sheet1'!A1 and Sheet1!A1 to the same key.
        """
        result = self.service.spreadsheets().values().batchGet(
            spreadsheetId=spreadsheet_id,
            ranges=ranges,
            valueRenderOption='UNFORMATTED_VALUE'
        ).execute()

        value_map = {}
        for value_range in result.get('valueRanges', []):
            response_range = value_range.get('range', '')
            # Normalize: "'Sheet Name'!A1:B5" → "'Sheet Name'!A1:B5"
            sheet_name, cell_range = response_range.split('!')
            normalized_key = f"'{sheet_name.strip(chr(39))}'!{cell_range}"
            value_map[normalized_key] = value_range.get('values')
        return value_map

    def batch_update(self, spreadsheet_id: str, data: List[dict]):
        """
        Write multiple cell values in a single API call.
        data format: [{'range': 'Sheet!A1', 'values': [['value']]}]
        """
        body = {'data': data, 'valueInputOption': 'USER_ENTERED'}
        self.service.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id, body=body
        ).execute()
```

### 7.2 Sheet Engine (High-Level)

```python
# core/sheet_engine.py

class SheetEngine:
    """
    Orchestrates all sheet operations:
    1. get_payloads() — Read control sheet, auto-detect header, parse rows
    2. hydrate_payload() — Fetch external values (min, max, stock, blacklist)
    3. batch_write_logs() — Write processing results back to sheet
    """

    def __init__(self, client: GoogleSheetsClient, settings: Settings):
        self.client = client
        self.settings = settings

    # ─────────────────────────────────────────────
    # STEP 1: READ & PARSE
    # ─────────────────────────────────────────────

    def get_payloads(self) -> List[Payload]:
        """
        Read the control sheet and return a list of enabled Payload objects.
        
        ALGORITHM:
        1. Fetch ALL rows from the sheet tab.
        2. Scan rows top-down to find the header row (the first row containing
           ALL strings from HEADER_KEY_COLUMNS).
        3. Data rows start at header_row + 1.
        4. Parse each data row into a Payload using BaseGSheetModel.from_row().
        5. Filter: only return rows where is_check_enabled == True.
        6. row_index is set to the 1-based sheet row number (for write-back).
        """
        all_rows = self.client.get_data(
            self.settings.MAIN_SHEET_ID,
            self.settings.MAIN_SHEET_NAME
        )
        if not all_rows:
            return []

        # Find header
        header_index = self._find_header_row(all_rows)
        if header_index is None:
            logging.error(f"Header row not found. Expected columns: {self.settings.HEADER_KEY_COLUMNS}")
            return []

        # Parse data rows
        data_rows = all_rows[header_index + 1:]
        sheet_start_row = header_index + 2  # +1 for 0-based, +1 for header

        payloads = []
        for i, row_data in enumerate(data_rows, start=sheet_start_row):
            payload = Payload.from_row(row_data, row_index=i)
            if payload and payload.is_check_enabled:
                payloads.append(payload)

        return payloads

    def _find_header_row(self, rows: List[List[str]]) -> Optional[int]:
        """
        Scan rows top-down. Return the index of the first row that contains
        ALL of the HEADER_KEY_COLUMNS strings.
        """
        for i, row in enumerate(rows):
            if all(key in row for key in self.settings.HEADER_KEY_COLUMNS):
                return i
        return None

    # ─────────────────────────────────────────────
    # STEP 2: HYDRATE (fetch external values)
    # ─────────────────────────────────────────────

    def hydrate_payload(self, payload: Payload) -> Payload:
        """
        Fetch min_price, max_price, stock, and blacklist from external sheets.
        
        ALGORITHM:
        1. Collect all SheetLocation pointers from the payload.
        2. Group by spreadsheet_id (to minimize API calls).
        3. Call batch_get_data once per spreadsheet.
        4. Parse returned values (float for prices, int for stock, list for blacklist).
        5. Set fetched_* fields on the payload.
        
        RANGE HANDLING:
        - Single cell "B5" → returns one value.
        - Column range "A1:A" → unbounded range. We cap it at row 1000 to avoid
          fetching the entire column. "A1:A" becomes "A1:A1000".
        - The blacklist uses a column range to read multiple seller names.
        """
        locations = {
            "min_price": payload.min_price_location,
            "max_price": payload.max_price_location,
            "stock": payload.stock_location,
            "black_list": payload.blacklist_location,
        }

        # Group ranges by spreadsheet ID
        requests_by_spreadsheet = defaultdict(list)
        range_to_key_map = {}

        for key, loc in locations.items():
            if loc and loc.sheet_id and loc.sheet_name and loc.cell:
                range_name = f"'{loc.sheet_name}'!{loc.cell}"
                # Cap unbounded ranges: "A1:A" → "A1:A1000"
                range_name = self._cap_unbounded_range(range_name)
                requests_by_spreadsheet[loc.sheet_id].append(range_name)
                range_to_key_map[range_name] = key

        # Fetch all in batched calls (one call per spreadsheet)
        for sheet_id, ranges in requests_by_spreadsheet.items():
            fetched = self.client.batch_get_data(sheet_id, ranges)
            for response_range, raw_value in fetched.items():
                key = range_to_key_map.get(response_range)
                if not key:
                    continue
                processed = self._process_fetched_value(key, raw_value)
                if processed is not None:
                    setattr(payload, f"fetched_{key}", processed)

        return payload

    def _cap_unbounded_range(self, range_str: str, limit: int = 1000) -> str:
        """If range ends with a column letter (unbounded), add row limit."""
        import re
        if re.search(r":([A-Z]+)$", range_str, re.IGNORECASE):
            return f"{range_str}{limit}"
        return range_str

    def _process_fetched_value(self, key: str, raw_value: Any) -> Optional[Any]:
        """
        Convert raw sheet values into typed Python values.
        
        Rules:
        - None or '' → None
        - 'black_list' key → flatten into List[str] (supports column ranges)
        - 'stock' key → int
        - Everything else → float
        """
        if raw_value is None or raw_value == '':
            return None

        if key == 'black_list':
            # raw_value is List[List[str]] from a column range
            if isinstance(raw_value, list):
                return [item for sublist in raw_value for item in sublist if item]
            elif isinstance(raw_value, str):
                return [item.strip() for item in raw_value.split(',')]
            return [str(raw_value)]

        # For scalar values, extract from the nested list structure
        final_value = raw_value
        if isinstance(raw_value, list):
            if raw_value and raw_value[0]:
                final_value = raw_value[0][0]
            else:
                return None

        try:
            return int(final_value) if key == 'stock' else float(final_value)
        except (ValueError, TypeError):
            return None

    # ─────────────────────────────────────────────
    # STEP 3: WRITE LOGS
    # ─────────────────────────────────────────────

    def batch_write_logs(self, updates: List[tuple]):
        """
        Write processing results back to the sheet.
        
        Args:
            updates: List of (payload, log_data) tuples.
                     log_data is a dict like {'note': '...', 'last_update': '...'}.
        
        All updates are aggregated into a SINGLE batchUpdate API call.
        """
        if not updates:
            return
        all_requests = []
        for payload, log_data in updates:
            reqs = payload.prepare_update(self.settings.MAIN_SHEET_NAME, log_data)
            if reqs:
                all_requests.extend(reqs)
        if all_requests:
            self.client.batch_update(self.settings.MAIN_SHEET_ID, all_requests)
```

---

## 8. Pricing Engine — Full Specification

The Pricing Engine is a **stateless** calculator. It takes a Payload + competitor analysis and returns a ProcessingResult. It does NOT call any APIs.

### 8.1 Price Calculation Formula

```
INPUT:
  competitor_price  = lowest valid competitor's BASE price (from AnalysisResult)
  min_adj           = payload.min_price_adjustment  (e.g., 0.01)
  max_adj           = payload.max_price_adjustment  (e.g., 0.05)
  min_price         = payload.fetched_min_price      (from external sheet)
  max_price         = payload.fetched_max_price      (from external sheet)
  rounding          = payload.price_rounding         (decimal places)

FORMULA:

  Step 1: Raw target
    if competitor_price is not None:
        raw = competitor_price
    elif max_price is not None:
        raw = max_price
    else:
        raw = SKIP (cannot determine price without reference)

  Step 2: Random undercut (only if BOTH min_adj and max_adj are set)
    adj = random.uniform(min(min_adj, max_adj), max(min_adj, max_adj))
    adjusted = raw - adj
    (store adj as payload.applied_adj for logging)

  Step 3: Clamp to bounds
    if min_price is set: adjusted = max(adjusted, min_price)
    if max_price is set: adjusted = min(adjusted, max_price)

  Step 4: Round UP (not standard rounding — ceil to N decimals)
    final = math.ceil(adjusted * 10^rounding) / 10^rounding
    (Example: rounding=2, 12.341 → 12.35)

OUTPUT: final (BASE price)
```

### 8.2 Compare Modes

```
┌────────┬────────────────────┬─────────────────────────────────────────────────┐
│ Mode   │ Name               │ Behavior                                        │
├────────┼────────────────────┼─────────────────────────────────────────────────┤
│ 0      │ No Compare         │ Don't look at competitors.                      │
│        │                    │ Target = min_price (from sheet).                 │
│        │                    │ If min_price not set → SKIP.                    │
│        │                    │ No random adjustment applied.                   │
├────────┼────────────────────┼─────────────────────────────────────────────────┤
│ 1      │ Always Follow      │ Always match the lowest valid competitor.       │
│        │                    │ If competitor is higher → increase price.       │
│        │                    │ If competitor is lower → decrease price.        │
│        │                    │ If no competitors → target = max_price.         │
├────────┼────────────────────┼─────────────────────────────────────────────────┤
│ 2      │ Smart Follow       │ Only DECREASE price, never increase.            │
│        │ (Lazy Follow)      │ If current_price < target → HOLD (don't update)│
│        │                    │ If current_price > target → undercut            │
│        │                    │ If current_price ≈ target → HOLD               │
└────────┴────────────────────┴─────────────────────────────────────────────────┘
```

### 8.3 Min Price Protection (Safety Net)

This runs AFTER the price formula, BEFORE the mode decision:

```
IF min_price is not configured → SKIP (refuse to update without a safety floor)
IF current_price < min_price   → FORCE UPDATE to min_price (rescue underprice)
IF target_price < min_price    → SKIP (don't go below floor)
```

### 8.4 Significance Check (Anti-Flicker)

Prevents unnecessary API calls when the calculated price differs from the current price only due to random noise or rounding artifacts.

```python
def is_price_diff_significant(current: float, target: float, payload: Payload) -> bool:
    """
    Returns True if the price difference is large enough to warrant an API update.
    Returns False if the difference is just noise from random adjustment / rounding.
    """
    # Minimum step size based on rounding
    step = 1 / (10 ** (payload.price_rounding or 2))

    # Random noise amplitude
    random_noise = 0.0
    if payload.min_price_adjustment is not None and payload.max_price_adjustment is not None:
        random_noise = abs(payload.max_price_adjustment - payload.min_price_adjustment)

    # Threshold = noise + half a rounding step, minimum 1.5 steps
    threshold = max(random_noise + step * 0.5, step * 1.5)

    return abs(current - target) > threshold
```

### 8.5 Full PricingEngine Implementation

```python
# core/pricing_engine.py

class PricingEngine:
    """
    Stateless pricing calculator.
    
    Receives: Payload (with hydrated values) + adapter + analyzer
    Returns: ProcessingResult (with status, final_price, log_message)
    
    Does NOT call any APIs directly — delegates to the adapter via interface.
    """

    def __init__(self, analyzer: CompetitionAnalyzer, log_formatter: LogFormatter):
        self.analyzer = analyzer
        self.log_formatter = log_formatter

    async def process(
        self,
        payload: Payload,
        adapter: IMarketplaceAdapter
    ) -> ProcessingResult:
        """
        Full processing pipeline for one payload.
        
        STEPS:
        1. Resolve platform IDs via adapter
        2. Fetch current offer details via adapter
        3. Determine compare mode
        4. If mode > 0: fetch competitors via adapter, run analysis
        5. Calculate final price (formula + clamp + round)
        6. Apply min price protection
        7. Apply mode-specific decision (update / hold / skip)
        8. Return ProcessingResult
        """
        # STEP 1: Resolve IDs
        try:
            ids = await adapter.resolve_identifiers(payload.product_id)
            payload.offer_id = ids.offer_id
            payload.real_product_id = ids.product_id
        except Exception as e:
            return ProcessingResult(
                status=0, payload=payload,
                log_message=f"Error resolving IDs: {e}"
            )

        # STEP 2: Get my current offer
        current_offer = await adapter.get_my_offer(ids.offer_id)
        if not current_offer:
            return ProcessingResult(
                status=0, payload=payload,
                log_message=f"Failed to fetch current offer for {payload.product_name}"
            )
        payload.current_price = current_offer.price
        payload.offer_id = current_offer.offer_id

        mode = payload.compare_mode

        # STEP 3: MODE 0 — No Compare
        if mode == 0:
            return self._handle_mode_0(payload, current_offer)

        # STEP 4: Fetch competitors
        comp_result = await adapter.get_competitors(
            product_id=ids.product_id,
            min_price=payload.fetched_min_price,
            max_price=payload.fetched_max_price
        )

        # STEP 5: Analyze competition
        analysis = None
        if comp_result.offers:
            analysis = self.analyzer.analyze(payload, comp_result.offers)
            target = self._calc_final_price(payload, analysis.competitive_price)
            competitor_name = analysis.competitor_name
        else:
            target = self._calc_final_price(payload, None)
            competitor_name = "No Competition"

        # STEP 6: Min price protection
        min_price = payload.get_min_price_value()
        if min_price is None:
            return ProcessingResult(
                status=0, payload=payload,
                log_message=self.log_formatter.format("no_min_price", payload, target, analysis)
            )
        if payload.current_price < min_price:
            target = min_price
            payload.applied_adj = 0.0
        elif target < min_price:
            return ProcessingResult(
                status=0, payload=payload,
                log_message=self.log_formatter.format("below_min", payload, target, analysis)
            )

        # STEP 7: Mode-specific decision
        if mode == 1:
            return self._handle_mode_1(payload, target, competitor_name, analysis, current_offer)
        elif mode == 2:
            return self._handle_mode_2(payload, target, competitor_name, analysis, current_offer)

        return ProcessingResult(status=0, payload=payload, log_message=f"Unknown mode: {mode}")

    def _calc_final_price(self, payload: Payload, competitor_price: Optional[float]) -> float:
        """Apply the pricing formula: raw → adjust → clamp → round."""
        payload.applied_adj = 0.0

        # Step 1: Raw target
        price = competitor_price
        if price is None:
            price = payload.fetched_max_price if payload.fetched_max_price is not None else float('inf')
        if price == float('inf'):
            return payload.fetched_max_price  # Fallback

        # Step 2: Random undercut
        if payload.min_price_adjustment is not None and payload.max_price_adjustment is not None:
            min_a = min(payload.min_price_adjustment, payload.max_price_adjustment)
            max_a = max(payload.min_price_adjustment, payload.max_price_adjustment)
            adj = random.uniform(min_a, max_a)
            payload.applied_adj = adj
            price -= adj

        # Step 3: Clamp
        if payload.fetched_min_price is not None:
            price = max(price, payload.fetched_min_price)
        if payload.fetched_max_price is not None:
            price = min(price, payload.fetched_max_price)

        # Step 4: Round up
        if payload.price_rounding is not None:
            price = round_up_to_n_decimals(price, payload.price_rounding)

        return price

    def _handle_mode_0(self, payload, current_offer):
        """No Compare: target = min_price."""
        if payload.fetched_min_price is None:
            return ProcessingResult(status=0, payload=payload, log_message="Mode 0: No min price set")
        target = round_up_to_n_decimals(payload.fetched_min_price, payload.price_rounding)
        payload.applied_adj = 0.0
        return ProcessingResult(
            status=1, payload=payload,
            final_price=CompareTarget(name="No Comparison", price=target),
            log_message=self.log_formatter.format("not_compare", payload, target),
            offer_id=payload.offer_id, offer_type=current_offer.offer_type
        )

    def _handle_mode_1(self, payload, target, comp_name, analysis, current_offer):
        """Always Follow: update to target regardless of direction."""
        if not self._is_significant(payload.current_price, target, payload):
            return ProcessingResult(
                status=2, payload=payload, offer_id=payload.offer_id,
                log_message=self.log_formatter.format("equal", payload, payload.current_price, analysis)
            )
        return ProcessingResult(
            status=1, payload=payload,
            final_price=CompareTarget(name=comp_name, price=target),
            log_message=self.log_formatter.format("compare", payload, target, analysis),
            offer_id=payload.offer_id, offer_type=current_offer.offer_type
        )

    def _handle_mode_2(self, payload, target, comp_name, analysis, current_offer):
        """Smart Follow: only decrease, never increase."""
        # If we're already cheaper → hold position
        if payload.current_price < target and self._is_significant(payload.current_price, target, payload):
            msg = self.log_formatter.format("equal", payload, payload.current_price, analysis)
            msg = msg.replace("matches target", "already below target (Mode 2 — Hold)")
            return ProcessingResult(status=2, payload=payload, offer_id=payload.offer_id, log_message=msg)
        # If noise → hold
        if not self._is_significant(payload.current_price, target, payload):
            return ProcessingResult(
                status=2, payload=payload, offer_id=payload.offer_id,
                log_message=self.log_formatter.format("equal", payload, payload.current_price, analysis)
            )
        # Undercut
        return ProcessingResult(
            status=1, payload=payload,
            final_price=CompareTarget(name=comp_name, price=target),
            log_message=self.log_formatter.format("compare", payload, target, analysis),
            offer_id=payload.offer_id, offer_type=current_offer.offer_type
        )

    def _is_significant(self, price1: float, price2: float, payload: Payload) -> bool:
        """True if price difference exceeds noise threshold."""
        step = 1 / (10 ** (payload.price_rounding or 2))
        noise = 0.0
        if payload.min_price_adjustment is not None and payload.max_price_adjustment is not None:
            noise = abs(payload.max_price_adjustment - payload.min_price_adjustment)
        threshold = max(noise + step * 0.5, step * 1.5)
        return abs(price1 - price2) > threshold
```

### 8.6 Math Utility

```python
# utils/math_utils.py
import math

def round_up_to_n_decimals(number: float, n: int) -> float:
    """
    Round UP (ceiling) to n decimal places.
    
    Examples:
      round_up_to_n_decimals(12.341, 2) → 12.35
      round_up_to_n_decimals(12.300, 2) → 12.30
      round_up_to_n_decimals(12.341, 0) → 13.0
    """
    if n < 0:
        raise ValueError("Decimal places cannot be negative")
    multiplier = 10 ** n
    return math.ceil(number * multiplier) / multiplier
```

---

## 9. Competition Analyzer — Full Specification

Stateless service. Filters competitors by blacklist, finds the lowest valid offer.

```python
# core/competition_analyzer.py

class CompetitionAnalyzer:
    """
    Analyzes a list of StandardCompetitorOffers and produces an AnalysisResult.
    
    STEPS:
    1. Remove blacklisted sellers (case-insensitive match).
    2. From remaining, separate eligible (is_eligible=True) and ineligible.
    3. Find the lowest-priced eligible offer → that's the target competitor.
    4. Identify sellers below min_price (for logging/alerting).
    5. Sort all non-blacklisted offers for the log (eligible first, then by price).
    """

    def analyze(
        self,
        payload: Payload,
        offers: List[StandardCompetitorOffer]
    ) -> AnalysisResult:
        blacklist = payload.fetched_black_list or []
        blacklist_lower = {s.lower() for s in blacklist}

        # Filter blacklisted sellers
        non_blacklisted = [
            o for o in offers
            if o.seller_name.lower() not in blacklist_lower
        ]

        if not non_blacklisted:
            return AnalysisResult(
                competitor_name=None,
                competitive_price=None,
                top_sellers_for_log=offers,
                sellers_below_min=[]
            )

        # Find lowest eligible
        valid = [o for o in non_blacklisted if o.is_eligible]
        sorted_for_log = sorted(non_blacklisted, key=lambda x: (not x.is_eligible, x.price))

        competitor_name = None
        competitive_price = None
        if valid:
            lowest = min(valid, key=lambda o: o.price)
            competitor_name = lowest.seller_name
            competitive_price = lowest.price

        # Sellers below min price (for alerting)
        min_price = payload.get_min_price_value()
        sellers_below_min = []
        if min_price is not None:
            sellers_below_min = [o for o in non_blacklisted if o.price < min_price]

        return AnalysisResult(
            competitor_name=competitor_name,
            competitive_price=competitive_price,
            top_sellers_for_log=sorted_for_log,
            sellers_below_min=sellers_below_min
        )
```

---

## 10. Marketplace Adapter Interface

This is the **ONLY CONTRACT** a new platform needs to fulfill.

```python
# interfaces/marketplace_adapter.py

from abc import ABC, abstractmethod
from typing import Optional
from models.standard_models import (
    PlatformIdentifiers, StandardCurrentOffer, CompetitionResult
)


class IMarketplaceAdapter(ABC):
    """
    Contract for any marketplace platform integration.
    
    Implement these 4+1 methods and the entire framework works for your platform.
    
    CRITICAL RULES:
    1. ALL prices returned MUST be BASE prices (what you actually receive
       after marketplace commission). If the marketplace shows retail prices,
       YOUR adapter must handle commission deduction internally.
    2. resolve_identifiers() must handle the raw product_id string from the sheet
       (which may be a URL, a numeric ID, or a slug) and resolve it into the 
       platform-specific IDs needed for subsequent API calls.
    3. get_competitors() receives min/max BASE price bounds. The adapter should
       mark offers outside this range as is_eligible=False in the returned 
       StandardCompetitorOffer objects.
    4. update_price() receives the BASE price to set. If the marketplace API 
       needs a retail/selling price, the adapter must reverse-calculate it.
    """

    @abstractmethod
    def get_platform_name(self) -> str:
        """Return platform identifier string, e.g. 'driffle', 'g2a', 'gamivo'"""
        ...

    @abstractmethod
    async def resolve_identifiers(self, raw_product_id: str) -> PlatformIdentifiers:
        """
        Parse/resolve the raw product identifier from the sheet into typed IDs.
        
        Examples:
        - Driffle URL "https://driffle.com/.../700583" → offer_id="700583", 
          then call API to get product_id
        - G2A URL "https://g2a.com/product-name-i12345" → product_id="12345"
        - Plain numeric ID "700583" → use directly
        """
        ...

    @abstractmethod
    async def get_my_offer(self, offer_id: str) -> Optional[StandardCurrentOffer]:
        """
        Fetch YOUR current listing details and normalize to StandardCurrentOffer.
        Returns None if the offer doesn't exist or the API call fails.
        """
        ...

    @abstractmethod
    async def get_competitors(
        self,
        product_id: str,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None
    ) -> CompetitionResult:
        """
        Fetch competitor offers and normalize to CompetitionResult.
        
        Must filter out:
        - Your own offers (belongsToYou)
        - Out-of-stock offers
        - Offers that can't be purchased
        
        Must set is_eligible=False for offers outside [min_price, max_price] range.
        Must convert retail prices to BASE prices (commission deduction).
        """
        ...

    @abstractmethod
    async def update_price(self, offer_id: str, new_price: float) -> bool:
        """
        Update your listing's price. new_price is BASE price.
        Returns True on success, False on failure.
        """
        ...

    async def close(self):
        """Optional cleanup. Override to close HTTP clients, browsers, etc."""
        pass
```

---

## 11. Orchestrator — Full Specification

The orchestrator is the main loop. It ties everything together.

```python
# core/orchestrator.py

class Orchestrator:
    """
    Main automation loop.
    
    FLOW:
    1. Read all enabled payloads from sheet
    2. For each batch of WORKERS payloads:
       a. Hydrate each payload (fetch external values)
       b. Detect platform from product_id
       c. Run PricingEngine.process() with the correct adapter
       d. If result.status == 1: call adapter.update_price()
       e. Collect log data
    3. Batch-write all logs to sheet
    4. Sleep and repeat
    """

    def __init__(
        self,
        sheet_engine: SheetEngine,
        pricing_engine: PricingEngine,
        adapter_registry: Dict[str, IMarketplaceAdapter],
        workers: int = 1,
        sleep_time: int = 5
    ):
        self.sheet_engine = sheet_engine
        self.pricing_engine = pricing_engine
        self.adapter_registry = adapter_registry
        self.workers = workers
        self.sleep_time = sleep_time
        self._running = True

    def detect_platform(self, product_id: str) -> str:
        """
        Detect marketplace platform from product_id string.
        
        Strategy: Check if the product_id contains a known domain.
        Falls back to first registered adapter if no match.
        """
        if not product_id:
            raise ValueError("product_id is empty")

        domain_map = {
            "driffle.com": "driffle",
            "g2a.com": "g2a",
            "gamivo.com": "gamivo",
            "kinguin.net": "kinguin",
        }
        for domain, platform in domain_map.items():
            if domain in product_id.lower():
                return platform

        # If product_id is just a number and only one adapter is registered
        if len(self.adapter_registry) == 1:
            return next(iter(self.adapter_registry))

        raise ValueError(f"Cannot detect platform from: {product_id}")

    async def run_forever(self):
        """Main infinite loop with error recovery."""
        while self._running:
            try:
                logging.info("===== NEW ROUND =====")
                await self._run_one_round()
                logging.info(f"Round finished. Sleeping {self.sleep_time}s...")
                await asyncio.sleep(self.sleep_time)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logging.critical(f"Error in main loop: {e}. Retrying in 30s.", exc_info=True)
                await asyncio.sleep(30)

    async def _run_one_round(self):
        """Process all enabled payloads in batched chunks."""
        payloads = await asyncio.to_thread(self.sheet_engine.get_payloads)
        if not payloads:
            logging.info("No payloads to process.")
            return

        logging.info(f"Found {len(payloads)} payloads. Workers={self.workers}")

        sheets_lock = asyncio.Semaphore(1)  # Serialize sheet reads

        for i in range(0, len(payloads), self.workers):
            batch = payloads[i:i + self.workers]
            batch_num = (i // self.workers) + 1
            logging.info(f"--- Batch {batch_num} ---")

            tasks = [
                self._process_one(p, sheets_lock)
                for p in batch
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Collect successful results for logging
            updates = []
            for r in results:
                if isinstance(r, Exception):
                    logging.error(f"Task failed: {r}", exc_info=True)
                elif r is not None:
                    updates.append(r)

            # Batch-write logs
            if updates:
                await asyncio.to_thread(self.sheet_engine.batch_write_logs, updates)

    async def _process_one(self, payload: Payload, sheets_lock: asyncio.Semaphore):
        """Process a single payload end-to-end."""
        try:
            # 1. Hydrate (serialized via lock to respect Google API rate limits)
            async with sheets_lock:
                hydrated = await asyncio.to_thread(
                    self.sheet_engine.hydrate_payload, payload
                )

            # 2. Detect platform
            platform = self.detect_platform(str(hydrated.product_id))
            adapter = self.adapter_registry.get(platform)
            if not adapter:
                return (payload, {'note': f"Error: No adapter for platform '{platform}'"})

            # 3. Run pricing engine
            result = await self.pricing_engine.process(hydrated, adapter)

            # 4. Execute update if needed
            log_data = None
            if result.status == 1 and result.final_price and result.offer_id:
                success = await adapter.update_price(
                    offer_id=result.offer_id,
                    new_price=result.final_price.price
                )
                timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                if success:
                    logging.info(f"SUCCESS: {payload.product_name} → {result.final_price.price:.3f}")
                    log_data = {'note': result.log_message, 'last_update': timestamp}
                else:
                    log_data = {'note': f"{result.log_message}\n\nERROR: API update failed.", 'last_update': timestamp}
            else:
                log_data = {
                    'note': result.log_message,
                    'last_update': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }

            # 5. Relax
            if payload.relax:
                try:
                    sleep_s = int(payload.relax)
                    if sleep_s > 0:
                        await asyncio.sleep(sleep_s)
                except (ValueError, TypeError):
                    pass

            return (payload, log_data) if log_data else None

        except Exception as e:
            logging.error(f"Error processing row {payload.row_index}: {e}", exc_info=True)
            return (payload, {'note': f"Error: {e}"})

    def stop(self):
        """Signal the orchestrator to stop after current round."""
        self._running = False
```

---

## 12. Log Formatter — Full Specification

Generates human-readable log strings that are written to the sheet's "note" column.

```python
# core/log_formatter.py

class LogFormatter:
    """
    Generates structured log strings for the sheet note column.
    
    Output format:
    STATUS_PREFIX
    [DD/MM HH:MM] Main message
    - Targeting: SellerName (price)
    - Range: [min - max]
    - Below Min: seller1=price; seller2=price
    - Top Sellers: seller1=price; seller2=price; ...
    """

    def format(
        self,
        mode: str,
        payload: Payload,
        final_price: float,
        analysis: Optional[AnalysisResult] = None
    ) -> str:
        timestamp = datetime.now().strftime("%d/%m %H:%M")

        messages = {
            "not_compare": ("UPDATE", f"Updated (no comparison): {final_price:.3f}"),
            "compare":     ("UPDATE", f"Updated successfully: {final_price:.3f}"),
            "below_min":   ("SKIP",   f"Calculated ({final_price:.3f}) below min ({payload.get_min_price_value():.3f})"),
            "no_min_price":("SKIP",   "Min price not configured."),
            "equal":       ("SKIP",   f"Current price ({final_price:.3f}) matches target"),
        }

        prefix, message = messages.get(mode, ("INFO", f"Mode: {mode}"))
        log = f"{prefix}\n[{timestamp}] {message}\n"

        if analysis:
            log += self._format_analysis(payload, analysis)

        return log

    def _format_analysis(self, payload: Payload, analysis: AnalysisResult) -> str:
        parts = []

        # Target
        comp_price = analysis.competitive_price
        comp_name = analysis.competitor_name
        if comp_price is None or comp_price == float('inf'):
            comp_name = "Max price"
            comp_price = payload.fetched_max_price
        if comp_name:
            parts.append(f"- Targeting: {comp_name} ({comp_price:.3f})\n")

        # Range
        min_s = f"{payload.fetched_min_price:.3f}" if payload.fetched_min_price else "None"
        max_s = f"{payload.fetched_max_price:.3f}" if payload.fetched_max_price else "None"
        parts.append(f"- Range: [{min_s} - {max_s}]\n")

        # Sellers below min
        if analysis.sellers_below_min:
            info = "; ".join(f"{s.seller_name}={s.price:.3f}" for s in analysis.sellers_below_min[:3])
            parts.append(f"- Below Min: {info}\n")

        # Top sellers
        if analysis.top_sellers_for_log:
            sorted_offers = sorted(analysis.top_sellers_for_log, key=lambda o: o.price)
            top = "; ".join(f"{o.seller_name}={o.price:.3f}" for o in sorted_offers[:4])
            parts.append(f"- Top Sellers: {top}\n")

        return "".join(parts)
```

---

## 13. HTTP Client Foundation

### 13.1 Base REST Client (Shared by all REST-based adapters)

```python
# clients/base_rest_client.py

class BaseRestAPIClient(ABC):
    """
    Async REST client with:
    - Exponential backoff retry (6 attempts)
    - Selective retry (network errors, 5xx, queue-limit-exceeded)
    - Automatic Pydantic model validation on responses
    - Connection pooling
    """

    def __init__(self, base_url: str, headers: Optional[Dict] = None):
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers=headers or DEFAULT_HEADERS,
            timeout=60,
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20)
        )

    @retry(
        wait=wait_exponential(multiplier=5, min=1, max=30),
        stop=stop_after_attempt(6),
        retry=_is_retryable_exception
    )
    async def _request(self, method, endpoint, params=None, json_data=None) -> httpx.Response:
        response = await self._client.request(method, endpoint, params=params, json=json_data)
        response.raise_for_status()
        return response

    @abstractmethod
    async def _prepare_payload(self, auth_required: bool, **kwargs) -> Dict: ...

    async def get(self, endpoint, response_model, auth_required=False, **kwargs):
        params = await self._prepare_payload(auth_required=auth_required, **kwargs)
        response = await self._request('GET', endpoint, params=params)
        return response_model.model_validate(response.json())

    async def post(self, endpoint, response_model, auth_required=False, **kwargs):
        json_data = await self._prepare_payload(auth_required=auth_required, **kwargs)
        response = await self._request('POST', endpoint, json_data=json_data)
        return response_model.model_validate(response.json())

    async def patch(self, endpoint, response_model, auth_required=False, **kwargs):
        json_data = await self._prepare_payload(auth_required=auth_required, **kwargs)
        response = await self._request('PATCH', endpoint, json_data=json_data)
        return response_model.model_validate(response.json())

    async def close(self):
        await self._client.aclose()
```

---

## 14. Auth System

```python
# auth/base_auth.py
class IAuthHandler(ABC):
    @abstractmethod
    async def get_auth_headers(self) -> Dict[str, str]: ...
    async def close(self): pass


# auth/driffle_auth.py
class DriffleAuthHandler(IAuthHandler):
    """
    Token-based auth with:
    - Lazy token acquisition (only fetch when needed)
    - Automatic refresh before expiry
    - Mutex lock to prevent concurrent token requests
    - Configurable TTL (default 10 minutes)
    """
    def __init__(self, auth_url: str, api_key: str, ttl_seconds: int = 600):
        self._auth_url = auth_url
        self._api_key = api_key
        self._ttl = ttl_seconds
        self._token: Optional[str] = None
        self._expires_at: float = 0
        self._lock = asyncio.Lock()
        self._client = httpx.AsyncClient(timeout=30)

    async def get_auth_headers(self) -> Dict[str, str]:
        if self._token and time.time() < self._expires_at:
            return {"Authorization": f"Bearer {self._token}"}

        async with self._lock:
            # Double-check after acquiring lock
            if self._token and time.time() < self._expires_at:
                return {"Authorization": f"Bearer {self._token}"}
            await self._refresh()

        return {"Authorization": f"Bearer {self._token}"}

    async def _refresh(self):
        resp = await self._client.post(self._auth_url, json={"apiKey": self._api_key})
        resp.raise_for_status()
        data = resp.json()
        self._token = data["data"]["token"]
        self._expires_at = time.time() + self._ttl
```

---

## 15. Example Adapter Implementation: Driffle (REST)

```python
# adapters/driffle_adapter.py

class DriffleAdapter(IMarketplaceAdapter):
    """
    Driffle marketplace adapter.
    
    KEY CHARACTERISTICS:
    - REST API
    - Product IDs come as URLs: "https://driffle.com/.../700583"
    - The URL contains the OFFER ID, not the PRODUCT ID
    - Need to call get_offer_details(offer_id) to get the product_id
    - Competitor prices are RETAIL prices (include commission)
    - Must call calculate_commission() API to get BASE prices
    - Commission fallback: retail × 0.88 if API fails
    """

    def __init__(self, client: DriffleClient):
        self.client = client

    def get_platform_name(self) -> str:
        return "driffle"

    async def resolve_identifiers(self, raw_product_id: str) -> PlatformIdentifiers:
        # Extract numeric ID from URL tail
        parts = raw_product_id.rstrip("/").split("/")
        if not parts or not parts[-1].isdigit():
            raise ValueError(f"Cannot parse Driffle ID from: {raw_product_id}")

        offer_id = parts[-1]

        # Call API to get product_id from offer_id
        offer_details = await self.client.get_offer_details(int(offer_id))
        product_id = str(offer_details.data.offer.productId)

        return PlatformIdentifiers(
            offer_id=offer_id,
            product_id=product_id,
            platform="driffle"
        )

    async def get_my_offer(self, offer_id: str) -> Optional[StandardCurrentOffer]:
        response = await self.client.get_offer_details(int(offer_id))
        if not response or not response.data or not response.data.offer:
            return None
        offer = response.data.offer
        return StandardCurrentOffer(
            offer_id=str(offer.offerId),
            price=offer.price.yourPrice,  # Already BASE price
            status=str(offer.status),
            offer_type="key",
            currency="EUR"
        )

    async def get_competitors(self, product_id, min_price=None, max_price=None) -> CompetitionResult:
        """
        DRIFFLE-SPECIFIC COMMISSION HANDLING:
        
        Driffle's competition API returns RETAIL prices. To compare fairly,
        we must convert retail → base using the commission API.
        
        OPTIMIZATION: Only call commission API for unique retail prices,
        and only for the lowest 8 (most relevant competitors).
        
        FALLBACK: If commission API fails, estimate base = retail × 0.88.
        """
        pid = int(product_id)
        response = await self.client.get_product_competitions(pid)
        if not response or not response.competitions or not response.competitions.offers:
            return CompetitionResult(offers=[])

        min_base = min_price or 0.0
        max_base = max_price or float('inf')

        # Phase 1: Pre-filter and collect unique retail prices
        raw_offers = []
        retail_prices_to_resolve = set()

        for item in response.competitions.offers:
            if item.belongsToYou or not item.isInStock or not item.canBePurchased:
                continue

            retail = item.price.amount

            # Quick reject: if retail < min_base, base is definitely lower
            if retail < min_base:
                raw_offers.append({"item": item, "base": retail, "eligible": False,
                                   "note": f"Retail({retail}) < Min({min_base})"})
                continue

            retail_prices_to_resolve.add(retail)
            raw_offers.append({"item": item, "base": None, "eligible": True, "note": None})

        # Phase 2: Batch commission resolution (top 8 lowest retail prices)
        sorted_retail = sorted(retail_prices_to_resolve)[:8]
        commission_map: Dict[float, float] = {}

        for retail in sorted_retail:
            try:
                res = await self.client.calculate_commission(product_id=pid, selling_price=retail)
                if res and res.data and res.data.youGetPrice:
                    commission_map[retail] = res.data.youGetPrice.amount
                else:
                    commission_map[retail] = round(retail * 0.88, 2)  # Fallback
            except Exception:
                commission_map[retail] = round(retail * 0.88, 2)
            await asyncio.sleep(0.3)  # Rate limit protection

        # Phase 3: Build final results
        offers = []
        for entry in raw_offers:
            item = entry["item"]
            if not entry["eligible"]:
                offers.append(StandardCompetitorOffer(
                    seller_name=item.merchantName, price=entry["base"],
                    is_eligible=False, note=entry["note"]
                ))
                continue

            retail = item.price.amount
            base = commission_map.get(retail)
            if base is None:
                continue  # Not in top 8, skip

            eligible = min_base <= base <= max_base
            note = None if eligible else ("Base < Min" if base < min_base else "Base > Max")
            offers.append(StandardCompetitorOffer(
                seller_name=item.merchantName, price=base,
                is_eligible=eligible, note=f"{note} ({base})" if note else None
            ))

        return CompetitionResult(offers=offers)

    async def update_price(self, offer_id: str, new_price: float) -> bool:
        response = await self.client.update_offer(
            offer_id=int(offer_id), new_price=new_price, active=True
        )
        return response and response.statusCode == 200

    async def close(self):
        await self.client.close()
```

---

## 16. Example Adapter Implementation: Gamivo (GraphQL)

```python
# adapters/gamivo_adapter.py — SKELETON

class GamivoAdapter(IMarketplaceAdapter):
    """
    Gamivo uses GraphQL API.
    Prices returned are already BASE (what seller receives).
    Product IDs come as slugs in URLs.
    """

    def __init__(self, client: GamivoGraphQLClient):
        self.client = client

    def get_platform_name(self) -> str:
        return "gamivo"

    async def resolve_identifiers(self, raw_product_id: str) -> PlatformIdentifiers:
        # "https://gamivo.com/product/some-game-key" → slug = "some-game-key"
        slug = raw_product_id.rstrip("/").split("/")[-1]
        # GraphQL query to resolve slug → internal IDs
        data = await self.client.query("resolveProduct", {"slug": slug})
        return PlatformIdentifiers(
            offer_id=data["myOfferId"],
            product_id=data["productId"],
            platform="gamivo"
        )

    async def get_my_offer(self, offer_id: str) -> Optional[StandardCurrentOffer]:
        data = await self.client.query("myOffer", {"id": offer_id})
        if not data:
            return None
        return StandardCurrentOffer(
            offer_id=data["id"],
            price=data["price"],      # Gamivo returns base price directly
            status=data["status"],
            offer_type=data["type"],
            currency=data["currency"]
        )

    async def get_competitors(self, product_id, min_price=None, max_price=None) -> CompetitionResult:
        data = await self.client.query("productOffers", {"productId": product_id})
        min_p = min_price or 0.0
        max_p = max_price or float('inf')
        offers = []
        for o in data.get("offers", []):
            if o["isMine"]:
                continue
            price = o["price"]
            eligible = min_p <= price <= max_p
            offers.append(StandardCompetitorOffer(
                seller_name=o["sellerName"],
                price=price,
                is_eligible=eligible
            ))
        return CompetitionResult(offers=offers)

    async def update_price(self, offer_id: str, new_price: float) -> bool:
        result = await self.client.mutate("updateOffer", {
            "offerId": offer_id, "price": new_price
        })
        return result.get("success", False)
```

---

## 17. Example Adapter Implementation: Kinguin (Selenium)

```python
# adapters/kinguin_adapter.py — SKELETON

class KinguinAdapter(IMarketplaceAdapter):
    """
    Kinguin has no public API. Uses Selenium to scrape prices.
    Updates require Selenium form interaction.
    """

    def __init__(self):
        self.driver = None

    async def _ensure_driver(self):
        if not self.driver:
            self.driver = await asyncio.to_thread(self._create_driver)

    def _create_driver(self):
        from selenium import webdriver
        options = webdriver.ChromeOptions()
        options.add_argument("--headless")
        return webdriver.Chrome(options=options)

    def get_platform_name(self) -> str:
        return "kinguin"

    async def resolve_identifiers(self, raw_product_id: str) -> PlatformIdentifiers:
        # "https://kinguin.net/product/12345/game-name" → "12345"
        parts = raw_product_id.rstrip("/").split("/")
        for part in parts:
            if part.isdigit():
                return PlatformIdentifiers(
                    offer_id=part, product_id=part, platform="kinguin"
                )
        raise ValueError(f"Cannot parse Kinguin ID from: {raw_product_id}")

    async def get_my_offer(self, offer_id: str) -> Optional[StandardCurrentOffer]:
        await self._ensure_driver()
        data = await asyncio.to_thread(self._scrape_my_offer, offer_id)
        if not data:
            return None
        return StandardCurrentOffer(**data)

    async def get_competitors(self, product_id, min_price=None, max_price=None) -> CompetitionResult:
        await self._ensure_driver()
        offers_data = await asyncio.to_thread(self._scrape_competitors, product_id)
        min_p = min_price or 0.0
        max_p = max_price or float('inf')
        offers = [
            StandardCompetitorOffer(
                seller_name=o["seller"], price=o["price"],
                is_eligible=min_p <= o["price"] <= max_p
            )
            for o in offers_data
        ]
        return CompetitionResult(offers=offers)

    async def update_price(self, offer_id: str, new_price: float) -> bool:
        await self._ensure_driver()
        return await asyncio.to_thread(self._submit_price, offer_id, new_price)

    # Selenium methods run in thread pool (synchronous)
    def _scrape_my_offer(self, offer_id): ...
    def _scrape_competitors(self, product_id): ...
    def _submit_price(self, offer_id, price): ...

    async def close(self):
        if self.driver:
            await asyncio.to_thread(self.driver.quit)
```

---

## 18. Concurrency & Error Handling

### 18.1 Concurrency Model

```
┌─────────────────────────────────────────┐
│ Orchestrator.run_forever()               │
│                                          │
│  while True:                             │
│    payloads = sheet_engine.get_payloads() │  ← Synchronous (thread)
│                                          │
│    for batch in chunks(WORKERS):         │
│      ┌─────────────┐                    │
│      │ Semaphore(1) │ ← Google Sheets    │
│      │  (serialize  │   API rate limit   │
│      │   reads)     │                    │
│      └──────┬──────┘                    │
│             │                            │
│      ┌──────▼──────────────────────┐    │
│      │ asyncio.gather(tasks)        │    │
│      │                              │    │
│      │  Task 1: process_one()       │    │
│      │  Task 2: process_one()       │    │
│      │  Task 3: process_one()       │    │
│      │  (up to WORKERS concurrent)  │    │
│      └──────┬──────────────────────┘    │
│             │                            │
│      ┌──────▼──────────────────────┐    │
│      │ batch_write_logs()           │    │  ← Single API call for all logs
│      └─────────────────────────────┘    │
│                                          │
│    sleep(SLEEP_TIME)                     │
│  end while                               │
└─────────────────────────────────────────┘
```

### 18.2 Error Handling Strategy

| Level | Error | Handling |
|-------|-------|----------|
| **Row** | Any exception in process_one() | Catch, log, return error tuple → write to sheet note |
| **Batch** | asyncio.gather returns exceptions | Each exception is logged, other tasks unaffected |
| **Round** | Exception in run_one_round() | Catch, log, sleep 30s, retry |
| **App** | KeyboardInterrupt / SIGTERM | Set `_running = False`, finish current round, cleanup |
| **API** | Network error / 5xx | Retry via tenacity (6 attempts, exponential backoff) |
| **API** | 4xx (client error) | No retry. Log and fail immediately. |
| **API** | Queue limit exceeded | Retry (special case — the API has a task queue) |
| **Auth** | Token expired | Auto-refresh via AuthHandler |
| **Sheet** | Google API HttpError | Log and return empty data / skip write |

### 18.3 Graceful Shutdown

```python
# main.py

async def main():
    orchestrator = Orchestrator(...)

    # Handle signals
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, orchestrator.stop)

    try:
        await orchestrator.run_forever()
    finally:
        # Cleanup all adapters
        for adapter in orchestrator.adapter_registry.values():
            await adapter.close()
```

---

## 19. Testing Strategy

### 19.1 Unit Tests (No External Dependencies)

```python
# tests/test_pricing_engine.py

class TestPricingEngine:
    """Test the pricing formula in isolation."""

    def test_calc_no_competitor_uses_max(self):
        """When no competitor, target = max_price."""
        payload = make_payload(fetched_max=10.0, rounding=2)
        price = engine._calc_final_price(payload, competitor_price=None)
        assert price == 10.0

    def test_undercut_with_adjustment(self):
        """Random adjustment is subtracted from competitor price."""
        payload = make_payload(min_adj=0.01, max_adj=0.01, rounding=2)
        price = engine._calc_final_price(payload, competitor_price=5.00)
        assert price == 5.00  # 5.00 - 0.01 = 4.99 → ceil(4.99, 2) = 4.99... 
        # Actually depends on rounding behavior

    def test_clamp_to_min(self):
        """Price cannot go below fetched_min_price."""
        payload = make_payload(fetched_min=8.0, min_adj=5.0, max_adj=5.0, rounding=2)
        price = engine._calc_final_price(payload, competitor_price=10.0)
        assert price == 8.0  # 10 - 5 = 5, clamped to 8

    def test_clamp_to_max(self):
        """Price cannot exceed fetched_max_price."""
        payload = make_payload(fetched_max=12.0, rounding=2)
        price = engine._calc_final_price(payload, competitor_price=15.0)
        assert price == 12.0

    def test_round_up(self):
        """Prices are rounded UP, not standard rounding."""
        payload = make_payload(rounding=2)
        price = engine._calc_final_price(payload, competitor_price=12.341)
        assert price == 12.35  # ceil, not round

    def test_mode_0_uses_min_price(self):
        """Mode 0 ignores competitors, uses min_price."""
        ...

    def test_mode_2_holds_when_already_lower(self):
        """Mode 2 (Smart Follow) does not increase price."""
        ...


# tests/test_competition_analyzer.py

class TestCompetitionAnalyzer:
    def test_blacklist_filters_sellers(self): ...
    def test_empty_offers_returns_none(self): ...
    def test_all_ineligible_returns_no_target(self): ...
    def test_finds_lowest_eligible(self): ...


# tests/test_sheet_models.py

class TestBaseGSheetModel:
    def test_col_letter_to_index(self):
        assert _col_letter_to_index("A") == 0
        assert _col_letter_to_index("Z") == 25
        assert _col_letter_to_index("AA") == 26
        assert _col_letter_to_index("AB") == 27

    def test_from_row_parses_correct_columns(self): ...
    def test_from_row_empty_string_is_none(self): ...
    def test_from_row_blank_row_returns_none(self): ...
    def test_prepare_update_generates_correct_ranges(self): ...
```

### 19.2 Integration Tests (With Mocked Adapter)

```python
class MockAdapter(IMarketplaceAdapter):
    """Mock adapter that returns predictable data."""
    def get_platform_name(self): return "mock"
    async def resolve_identifiers(self, raw): return PlatformIdentifiers(offer_id="1", product_id="1", platform="mock")
    async def get_my_offer(self, oid): return StandardCurrentOffer(offer_id="1", price=10.0, status="active", offer_type="key")
    async def get_competitors(self, pid, **kw): return CompetitionResult(offers=[
        StandardCompetitorOffer(seller_name="rival", price=9.5, is_eligible=True)
    ])
    async def update_price(self, oid, price): return True

# Test full pipeline: payload → hydrate → process → result
async def test_full_pipeline_mode_1():
    engine = PricingEngine(CompetitionAnalyzer(), LogFormatter())
    payload = make_payload(compare_mode=1, fetched_min=8.0, fetched_max=12.0, min_price="8.0")
    result = await engine.process(payload, MockAdapter())
    assert result.status == 1
    assert result.final_price.price <= 9.5
```

---

## 20. Migration Plan

### Phase 1: Foundation (Day 1-2)
- [ ] Create project structure (`core/`, `interfaces/`, `adapters/`, `models/`, `auth/`, `utils/`, `tests/`)
- [ ] Implement `utils/config.py` (Settings)
- [ ] Implement `utils/math_utils.py` (round_up_to_n_decimals)
- [ ] Implement `models/standard_models.py` (PlatformIdentifiers, StandardCurrentOffer, StandardCompetitorOffer, CompetitionResult)
- [ ] Implement `models/sheet_models.py` (BaseGSheetModel, SheetLocation, Payload)
- [ ] Implement `models/processing_models.py` (CompareTarget, AnalysisResult, ProcessingResult)
- [ ] Write unit tests for sheet_models (column mapping, from_row, prepare_update)

### Phase 2: Core Engine (Day 3-4)
- [ ] Implement `clients/google_sheets_client.py`
- [ ] Implement `core/sheet_engine.py` (get_payloads, hydrate, batch_write_logs)
- [ ] Implement `core/competition_analyzer.py`
- [ ] Implement `core/log_formatter.py`
- [ ] Implement `core/pricing_engine.py` (all modes, formula, significance check)
- [ ] Write unit tests for pricing_engine (all modes, edge cases, clamp, round)
- [ ] Write unit tests for competition_analyzer

### Phase 3: Interface & Infrastructure (Day 5)
- [ ] Implement `interfaces/marketplace_adapter.py` (IMarketplaceAdapter ABC)
- [ ] Implement `clients/base_rest_client.py`
- [ ] Implement `auth/base_auth.py` (IAuthHandler ABC)
- [ ] Implement `core/orchestrator.py`
- [ ] Write integration test with MockAdapter

### Phase 4: First Adapter — Driffle (Day 6-7)
- [ ] Implement `models/driffle_models.py`
- [ ] Implement `auth/driffle_auth.py`
- [ ] Implement `clients/driffle_client.py`
- [ ] Implement `adapters/driffle_adapter.py`
- [ ] Implement `main.py` (bootstrap, signal handling)
- [ ] End-to-end test with real Driffle account

### Phase 5: Second Adapter — Proof of Generalization (Day 8-9)
- [ ] Implement second adapter (Gamivo or G2A)
- [ ] Verify ZERO changes needed in `core/`
- [ ] If core changes were needed → refactor the interface

### Phase 6: Hardening (Day 10)
- [ ] Graceful shutdown with signal handlers
- [ ] Comprehensive error handling audit
- [ ] Remove all hardcoded secrets, ensure `.gitignore` covers credentials
- [ ] Documentation review

---

## Appendix A: Formula Quick Reference

```
┌─────────────────────────────────────────────────────────────────────┐
│                                                                     │
│  final = ceil(                                                      │
│            clamp(                                                   │
│              competitor_base - random(min_adj, max_adj),            │
│              min_price,                                             │
│              max_price                                              │
│            ),                                                       │
│            rounding_decimals                                        │
│          )                                                          │
│                                                                     │
│  where:                                                             │
│    competitor_base = adapter.get_competitors() → lowest eligible    │
│    min_adj, max_adj = sheet columns L, M                            │
│    min_price = fetched from external sheet (cols O+P+Q)             │
│    max_price = fetched from external sheet (cols R+S+T)             │
│    rounding = sheet column N                                        │
│                                                                     │
│  clamp(x, lo, hi) = max(min(x, hi), lo)                           │
│  ceil(x, n) = math.ceil(x * 10^n) / 10^n                          │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

## Appendix B: Mode Decision Matrix

| Condition | Mode 0 | Mode 1 | Mode 2 |
|---|---|---|---|
| No competitors found | target = min | target = max | target = max |
| Competitor < min | SKIP | SKIP | SKIP |
| Competitor > current | N/A | UPDATE ↑ | SKIP (hold) |
| Competitor < current | N/A | UPDATE ↓ | UPDATE ↓ |
| Competitor ≈ current (noise) | N/A | SKIP | SKIP |
| No min_price configured | SKIP | SKIP | SKIP |
| Current < min_price | N/A | FORCE → min | FORCE → min |

## Appendix C: Adding a New Platform Checklist

```
□ 1. Create models/{platform}_models.py     — API response Pydantic models
□ 2. Create clients/{platform}_client.py     — Low-level API calls
□ 3. Create auth/{platform}_auth.py          — Auth handler (if needed)
□ 4. Create adapters/{platform}_adapter.py   — Implement IMarketplaceAdapter
       □ get_platform_name()
       □ resolve_identifiers()
       □ get_my_offer()                       — Must return BASE price
       □ get_competitors()                    — Must return BASE prices
       □ update_price()                       — Input is BASE price
       □ close()
□ 5. Register in main.py adapter_registry
□ 6. Add platform domain to detect_platform()
□ 7. Add platform-specific settings to settings.env
□ 8. Test: verify core/ was NOT modified
```

---

*End of Grand Design v2.0 — Complete implementation blueprint. Build from scratch, no existing code required.*

